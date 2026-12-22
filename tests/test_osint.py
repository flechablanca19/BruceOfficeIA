import io
import json
import socket
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import osint_collect as oc  # noqa: E402
from init_db import init_database  # noqa: E402

SCHEMA = ROOT / "db" / "schema.sql"
CODE = "ENG-OSINT-001"
TARGET = "203.0.113.10"


def _make_db(tmp: Path) -> tuple[Path, int]:
    db = tmp / "redteam.db"
    with redirect_stdout(io.StringIO()):
        init_database(db, SCHEMA, seed=False)
    with sqlite3.connect(db) as conn:
        eng_id = conn.execute(
            "INSERT INTO engagements (code, client_name, start_date) VALUES (?, 'Cliente', '2026-01-01')",
            (CODE,),
        ).lastrowid
        conn.execute(
            "INSERT INTO assets (engagement_id, identifier, asset_type) VALUES (?, ?, 'ip')",
            (eng_id, TARGET),
        )
    return db, eng_id


class _FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload
        self.raised = False

    def raise_for_status(self):
        self.raised = True

    def json(self):
        return self.payload


class TestOsintCollectors(unittest.TestCase):
    def test_fetch_json_uses_user_agent_and_timeout(self):
        resp = _FakeResponse({"ok": True})
        with mock.patch.object(oc.requests, "get", return_value=resp) as get:
            data, status = oc._fetch_json("https://example.test/x", 7)
        self.assertEqual((data, status), ({"ok": True}, 200))
        self.assertTrue(resp.raised)
        self.assertEqual(get.call_args.kwargs["timeout"], 7)
        self.assertEqual(get.call_args.kwargs["headers"]["User-Agent"], oc.USER_AGENT)

    def test_collect_rdap(self):
        payload = {"handle": "NET-1", "name": "LAB", "country": "ES"}
        with mock.patch.object(oc, "_fetch_json", return_value=(payload, 200)):
            out = oc.collect_rdap(TARGET, 5)
        self.assertEqual(out["http_status"], 200)
        self.assertEqual(out["claims"][0]["category"], "registro")
        self.assertIn("NET-1", out["claims"][0]["value"])

    def test_collect_ripestat(self):
        payload = {"data": {"prefixes": [{"prefix": "203.0.113.0/24", "asns": [{"asn": 64500}]}]}}
        with mock.patch.object(oc, "_fetch_json", return_value=(payload, 200)):
            out = oc.collect_ripestat(TARGET, 5)
        self.assertEqual(len(out["claims"]), 1)
        self.assertIn("203.0.113.0/24 (AS64500)", out["claims"][0]["value"])

    def test_collect_shodan_internetdb(self):
        payload = {
            "ports": [22, 443],
            "cpes": ["cpe:/a:openbsd:openssh:9.6"],
            "vulns": ["CVE-2024-0001"],
            "hostnames": ["host.lab"],
        }
        with mock.patch.object(oc, "_fetch_json", return_value=(payload, 200)):
            out = oc.collect_shodan_internetdb(TARGET, 5)
        categories = {c["category"] for c in out["claims"]}
        self.assertEqual(categories, {"puertos_reportados", "cpes", "cves_reportados", "dns"})
        self.assertEqual(out["claims"][0]["value"], "22, 443")

    def test_collect_shodan_non_dict_payload(self):
        with mock.patch.object(oc, "_fetch_json", return_value=(["x"], 200)):
            out = oc.collect_shodan_internetdb(TARGET, 5)
        self.assertEqual(out["claims"], [])

    def test_collect_crt_sh(self):
        payload = [
            {"name_value": "a.lab.example\\nb.lab.example"},
            {"name_value": "b.lab.example"},
        ]
        with mock.patch.object(oc, "_fetch_json", return_value=(payload, 200)):
            out = oc.collect_crt_sh("lab.example", 5)
        self.assertEqual(len(out["claims"]), 1)
        self.assertIn("2 certificado(s)", out["claims"][0]["value"])

    def test_collect_ripestat_malformed_entries(self):
        payload = {"data": {"prefixes": ["entrada-invalida"]}}
        with mock.patch.object(oc, "_fetch_json", return_value=(payload, 200)):
            out = oc.collect_ripestat(TARGET, 5)
        self.assertEqual(out["claims"], [])
        self.assertEqual(out["http_status"], 200)

    def test_collect_wayback_extracts_urls_and_sensitive_paths(self):
        payload = [
            ["original", "timestamp", "statuscode"],
            ["https://lab.example/", "20200101", "200"],
            ["https://lab.example/admin/login", "20200102", "200"],
            ["https://lab.example/about", "20200103", "200"],
        ]
        with mock.patch.object(oc, "_fetch_json", return_value=(payload, 200)):
            out = oc.collect_wayback("lab.example", 5)
        cats = {c["category"]: c for c in out["claims"]}
        self.assertIn("exposicion_web", cats)
        self.assertIn("rutas_expuestas", cats)
        self.assertIn("admin/login", cats["rutas_expuestas"]["value"])
        self.assertIn("3 URL(s)", cats["exposicion_web"]["value"])

        with mock.patch.object(oc, "_fetch_json", return_value=(["x"], 200)):
            empty = oc.collect_wayback("lab.example", 5)
        self.assertEqual(empty["claims"], [])

    def test_serialize_payload_truncates_large_payload(self):
        big = {"data": "x" * 1000}
        text = oc._serialize_payload(big, 300)
        parsed = json.loads(text)
        self.assertTrue(parsed["truncated"])
        self.assertGreater(parsed["original_bytes"], 300)
        self.assertEqual(len(parsed["original_sha256"]), 64)
        self.assertNotIn("truncated", oc._serialize_payload({"a": 1}, 4096))

    def test_collect_reverse_dns_success_and_error(self):
        with mock.patch.object(
            oc.socket, "gethostbyaddr", return_value=("host.example", ["alias.example"], [TARGET])
        ):
            out = oc.collect_reverse_dns(TARGET, 5)
        self.assertEqual(out["payload"]["ptr"], "host.example")
        self.assertIn("alias.example", out["claims"][0]["value"])

        with mock.patch.object(oc.socket, "gethostbyaddr", side_effect=socket.herror("sin ptr")):
            out = oc.collect_reverse_dns(TARGET, 5)
        self.assertIsNone(out["payload"]["ptr"])
        self.assertIn("sin PTR", out["claims"][0]["value"])


class TestOsintMain(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db, self.eng_id = _make_db(self.tmp)
        self.out_root = self.tmp / "evidence"

    def tearDown(self):
        self._tmp.cleanup()

    def _run_main(self, argv: list[str]) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["osint_collect.py", *argv]),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            oc.main()
        return out.getvalue(), err.getvalue()

    def test_dry_run_does_not_write(self):
        stdout, _ = self._run_main(
            [
                "--code",
                CODE,
                "--asset-id",
                "1",
                "--db",
                str(self.db),
                "--out-root",
                str(self.out_root),
                "--dry-run",
            ]
        )
        data = json.loads(stdout.split("\n[DRY-RUN]")[0])
        self.assertTrue(data["dry_run"])
        self.assertTrue(any("rdap" in req for req in data["planned_requests"]))
        self.assertFalse(self.out_root.exists())
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM osint_sources").fetchone()[0], 0)

    def test_collect_registers_source_and_unverified_claims(self):
        def fake_collector(identifier: str, _timeout: int) -> dict:
            return {
                "url": f"https://rdap.org/ip/{identifier}",
                "query": identifier,
                "payload": {"handle": "NET-1"},
                "http_status": 200,
                "claims": [
                    {
                        "category": "registro",
                        "claim": "Registro RDAP",
                        "value": "NET-1",
                        "confidence": "high",
                    }
                ],
            }

        with mock.patch.dict(oc.COLLECTORS, {"rdap": fake_collector}):
            stdout, _ = self._run_main(
                [
                    "--code",
                    CODE,
                    "--asset-id",
                    "1",
                    "--sources",
                    "rdap",
                    "--db",
                    str(self.db),
                    "--out-root",
                    str(self.out_root),
                    "--delay",
                    "0",
                ]
            )
        result = json.loads(stdout)
        self.assertEqual(result["results"][0]["status"], "ok")
        self.assertEqual(result["results"][0]["claims"], 1)
        raw_files = list((self.out_root / CODE / "osint").glob("rdap_*.json"))
        self.assertEqual(len(raw_files), 1)

        with sqlite3.connect(self.db) as conn:
            source = conn.execute(
                "SELECT source_name, source_type, raw_sha256 FROM osint_sources"
            ).fetchone()
            finding = conn.execute(
                "SELECT category, claim, verified FROM osint_findings"
            ).fetchone()
            log = conn.execute(
                "SELECT agent_name FROM agent_logs WHERE agent_name = 'social-engineering-specialist'"
            ).fetchone()
        self.assertEqual(source[0:2], ("rdap", "passive"))
        self.assertEqual(len(source[2]), 64)
        self.assertEqual(finding, ("registro", "Registro RDAP", 0))
        self.assertEqual(log, ("social-engineering-specialist",))

    def test_collector_error_is_recorded_without_claims(self):
        def failing_collector(_identifier: str, _timeout: int) -> dict:
            raise requests.ConnectionError("sin red")

        with mock.patch.dict(oc.COLLECTORS, {"rdap": failing_collector}):
            stdout, stderr = self._run_main(
                [
                    "--code",
                    CODE,
                    "--asset-id",
                    "1",
                    "--sources",
                    "rdap",
                    "--db",
                    str(self.db),
                    "--out-root",
                    str(self.out_root),
                    "--delay",
                    "0",
                ]
            )
        result = json.loads(stdout)
        self.assertEqual(result["results"][0]["status"], "error")
        self.assertIn("fallaron", stderr)
        with sqlite3.connect(self.db) as conn:
            source = conn.execute("SELECT notes FROM osint_sources").fetchone()
            findings = conn.execute("SELECT COUNT(*) FROM osint_findings").fetchone()[0]
        self.assertEqual(source[0], "error: ConnectionError")
        self.assertEqual(findings, 0)

    def test_dry_run_plans_wayback_for_domain_and_omits_shodan(self):
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "INSERT INTO assets (engagement_id, identifier, asset_type) VALUES (?, ?, 'webapp')",
                (self.eng_id, "https://lab.example"),
            )
        stdout, _ = self._run_main(
            [
                "--code",
                CODE,
                "--asset-id",
                "2",
                "--db",
                str(self.db),
                "--out-root",
                str(self.out_root),
                "--dry-run",
                "--compact",
            ]
        )
        payload = json.loads(stdout.split("\n[DRY-RUN]")[0])
        joined = "\n".join(payload["planned_requests"])
        self.assertIn("wayback: https://web.archive.org/cdx/search/cdx?url=lab.example", joined)
        self.assertIn("crt-sh", joined)
        self.assertNotIn("shodan", joined)
        self.assertEqual(payload["asset"], "lab.example")
        self.assertFalse(self.out_root.exists())

    def test_parallel_workers_register_all_sources(self):
        def fake_collector(name):
            def _collector(identifier: str, _timeout: int) -> dict:
                return {
                    "url": f"https://example.test/{name}",
                    "query": identifier,
                    "payload": {"name": name},
                    "http_status": 200,
                    "claims": [
                        {
                            "category": "prueba",
                            "claim": name,
                            "value": identifier,
                            "confidence": "medium",
                        }
                    ],
                }

            return _collector

        with mock.patch.dict(
            oc.COLLECTORS, {"rdap": fake_collector("rdap"), "ripestat": fake_collector("ripestat")}
        ):
            stdout, _ = self._run_main(
                [
                    "--code",
                    CODE,
                    "--asset-id",
                    "1",
                    "--sources",
                    "rdap,ripestat",
                    "--db",
                    str(self.db),
                    "--out-root",
                    str(self.out_root),
                    "--workers",
                    "2",
                    "--delay",
                    "0",
                ]
            )
        result = json.loads(stdout)
        self.assertEqual([r["source"] for r in result["results"]], ["rdap", "ripestat"])
        self.assertTrue(all(r["status"] == "ok" for r in result["results"]))
        with sqlite3.connect(self.db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM osint_sources").fetchone()[0]
        self.assertEqual(count, 2)

    def test_workers_must_be_positive(self):
        with self.assertRaises(SystemExit) as ctx:
            self._run_main(
                ["--code", CODE, "--asset-id", "1", "--workers", "0", "--db", str(self.db)]
            )
        self.assertIn("--workers", str(ctx.exception))

    def test_sequential_delay_uses_sleep_between_sources(self):
        def fake_collector(identifier: str, _timeout: int) -> dict:
            return {
                "url": "https://example.test/x",
                "query": identifier,
                "payload": {"ok": True},
                "http_status": 200,
                "claims": [],
            }

        with (
            mock.patch.dict(oc.COLLECTORS, {"rdap": fake_collector, "ripestat": fake_collector}),
            mock.patch.object(oc.time, "sleep") as sleep,
        ):
            stdout, _ = self._run_main(
                [
                    "--code",
                    CODE,
                    "--asset-id",
                    "1",
                    "--sources",
                    "rdap,ripestat",
                    "--db",
                    str(self.db),
                    "--out-root",
                    str(self.out_root),
                    "--delay",
                    "0.5",
                ]
            )
        sleep.assert_called_once_with(0.5)
        result = json.loads(stdout)
        self.assertEqual(len(result["results"]), 2)

    def test_unknown_source_and_foreign_asset_are_rejected(self):
        with self.assertRaises(SystemExit):
            self._run_main(
                ["--code", CODE, "--asset-id", "1", "--sources", "inventada", "--db", str(self.db)]
            )
        with self.assertRaises(SystemExit):
            self._run_main(
                [
                    "--code",
                    CODE,
                    "--asset-id",
                    "999",
                    "--sources",
                    "rdap",
                    "--db",
                    str(self.db),
                    "--dry-run",
                ]
            )


if __name__ == "__main__":
    unittest.main()
