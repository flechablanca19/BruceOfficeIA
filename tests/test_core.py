import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bruce_lib  # noqa: E402
import parse_tools  # noqa: E402
import validate_report as validate_cli  # noqa: E402
from bruce_lib import (  # noqa: E402
    check_scope,
    check_scope_many,
    emit_json,
    extract_host,
    parse_iso_utc,
    sanitize_internal_paths,
    target_matches_asset,
    write_private,
)
from cvss_util import cvss31_base_score, severity_from_score  # noqa: E402
from parse_tools import parse_gobuster, parse_headers, parse_nikto, parse_nmap_xml  # noqa: E402
from validate_report import validate  # noqa: E402


class TestCVSS(unittest.TestCase):
    def test_known_vectors(self):
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"), 9.8)
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N"), 7.5)
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:L"), 7.3)
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N"), 5.3)
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:L/I:N/A:N"), 3.7)
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N"), 6.1)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            cvss31_base_score("AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H")
        with self.assertRaises(ValueError):
            cvss31_base_score("CVSS:3.1/AV:N/AC:L")

    def test_invalid_tokens_scope_and_zero_impact(self):
        with self.assertRaises(ValueError):
            cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/SIN_DOS_PUNTOS")
        with self.assertRaises(ValueError):
            cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:X/C:H/I:H/A:H")
        self.assertEqual(cvss31_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N"), 0.0)

    def test_severity(self):
        self.assertEqual(severity_from_score(9.8), "Critical")
        self.assertEqual(severity_from_score(7.3), "High")
        self.assertEqual(severity_from_score(5.3), "Medium")
        self.assertEqual(severity_from_score(3.7), "Low")
        self.assertEqual(severity_from_score(0.0), "Info")


class TestScope(unittest.TestCase):
    def test_target_matches(self):
        self.assertTrue(target_matches_asset("209.13.97.59", "209.13.97.59", "ip"))
        self.assertTrue(target_matches_asset("209.13.97.59", "209.13.97.0/24", "network"))
        self.assertFalse(target_matches_asset("209.13.97.60", "209.13.97.59", "ip"))
        self.assertTrue(
            target_matches_asset("https://app.lab.local/login", "app.lab.local", "webapp")
        )
        self.assertTrue(target_matches_asset("sub.app.lab.local", "app.lab.local", "domain"))
        self.assertFalse(target_matches_asset("evil-app.lab.local", "app.lab.local", "domain"))
        self.assertFalse(target_matches_asset("127.0.0.1", "209.13.97.59", "ip"))
        self.assertFalse(target_matches_asset("", "209.13.97.59", "ip"))
        self.assertFalse(target_matches_asset("not-an-ip-or-domain/xx", "app.lab.local", "webapp"))

    def test_sanitize_internal_paths_redacts_any_user_home(self):
        text = "ver /home/operador/scan.txt y /Users/alice/nota.md y /root/.ssh/id_rsa"
        cleaned, count = sanitize_internal_paths(text)
        self.assertEqual(count, 3)
        self.assertNotIn("operador", cleaned)
        self.assertNotIn("alice", cleaned)
        self.assertIn("<ruta-interna-redactada>", cleaned)

    def test_check_scope_db(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "test.db"
            conn = sqlite3.connect(db)
            conn.executescript((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
            conn.execute(
                "INSERT INTO engagements (code, client_name, start_date) VALUES ('ENG-T', 'Test', '2026-01-01')"
            )
            conn.execute(
                "INSERT INTO assets (engagement_id, identifier, asset_type) VALUES (1, '10.0.0.0/24', 'network')"
            )
            conn.commit()
            conn.close()

            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            self.assertTrue(check_scope(conn, "ENG-T", "10.0.0.5")["allowed"])
            self.assertFalse(check_scope(conn, "ENG-T", "10.0.1.5")["allowed"])
            batch = check_scope_many(conn, "ENG-T", ["10.0.0.5", "10.0.1.5"])
            self.assertFalse(batch["all_allowed"])
            self.assertEqual([r["allowed"] for r in batch["results"]], [True, False])
            self.assertEqual(batch["engagement_code"], "ENG-T")
            conn.close()

    def test_bruce_lib_edge_paths(self):
        self.assertEqual(parse_iso_utc("2026-01-01T00:00:00").isoformat(), "2026-01-01T00:00:00+00:00")
        self.assertEqual(extract_host(""), "")
        self.assertEqual(extract_host("Example.COM:8443"), "example.com")
        self.assertEqual(extract_host("https://Sub.Example.COM/x"), "sub.example.com")
        # IP literal frente a identificador de activo no parseable como red.
        self.assertFalse(target_matches_asset("10.0.0.1", "no-es-red", "ip"))
        # Identificador sin host extraíble.
        self.assertFalse(target_matches_asset("example.com", "https://", "webapp"))

        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "priv" / "file.txt"
            with mock.patch.object(bruce_lib.os, "chmod", side_effect=[OSError("no"), None]):
                write_private(target, "hola")
            self.assertEqual(target.read_text(encoding="utf-8"), "hola")
            with mock.patch.object(bruce_lib.os, "chmod", side_effect=[OSError("no"), None]):
                write_private(Path(td) / "priv" / "bin.dat", b"bin")
            self.assertEqual((Path(td) / "priv" / "bin.dat").read_bytes(), b"bin")

    def test_emit_json_compact(self):
        out = io.StringIO()
        with redirect_stdout(out):
            emit_json({"b": [1, 2], "a": "x"}, compact=True)
        self.assertEqual(out.getvalue().strip(), '{"a":"x","b":[1,2]}')


class TestParsers(unittest.TestCase):
    def test_gobuster(self):
        text = "/prueba/ (Status: 200) [Size: 969]\n/admin (Status: 403) [Size: 310]\nhttp://x/y (Status: 301) [Size: 0] [--> http://x/\n"
        out = parse_gobuster(text)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["by_status"]["200"], 1)
        self.assertEqual(out["entries"][1]["status"], 403)

    def test_headers(self):
        text = "HTTP/1.1 200 OK\r\nServer: Apache/2.2.11\r\nX-Powered-By: PHP/5.2.9\r\n\r\n"
        out = parse_headers(text)
        self.assertEqual(out["count"], 1)
        self.assertEqual(out["responses"][0]["status"], 200)
        self.assertIn("content-security-policy", out["responses"][0]["missing_security_headers"])
        self.assertNotIn("server", [h for h in out["responses"][0]["missing_security_headers"]])

    def test_nikto(self):
        text = (
            "+ Target IP:          209.13.97.59\n"
            "+ Target Port:        80\n"
            "+ Server: Apache/2.2.11\n"
            "+ /prueba/: Directory indexing found.\n"
            "+ OSVDB-877: /: TRACE Method Is Active. CVE-2003-1418\n"
        )
        out = parse_nikto(text)
        self.assertEqual(out["target"].get("ip"), "209.13.97.59")
        self.assertEqual(out["server"], "Apache/2.2.11")
        self.assertGreaterEqual(out["record_count"], 2)
        refs = [r for r in out["records"] if r["references"]]
        self.assertTrue(any("CVE-2003-1418" in r["references"] for r in refs))


class TestParserEdgesAndCli(unittest.TestCase):
    def test_parser_edge_cases(self):
        noise = parse_nikto("linea sin prefijo\n+ Target Hostname: example.test\n")
        self.assertEqual(noise["target"]["hostname"], "example.test")
        self.assertEqual(noise["record_count"], 0)

        empty = parse_gobuster("\n  \nlinea sin formato\n")
        self.assertEqual(empty["count"], 0)

        responses = parse_headers("HTTP/1.1 200 OK\nServer: nginx\nHTTP/1.1 404 Not Found\n")
        self.assertEqual(responses["count"], 2)
        self.assertEqual(responses["responses"][1]["status"], 404)

    def test_parse_nmap_xml_skips_hosts_without_ip(self):
        xml = (
            "<nmaprun><host><status state='up'/>"
            "<address addr='AA:BB:CC:DD:EE:FF' addrtype='mac'/></host></nmaprun>"
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "scan.xml"
            path.write_text(xml, encoding="utf-8")
            parsed = parse_nmap_xml(path)
        self.assertEqual(parsed["host_count"], 0)

    def test_parse_tools_cli_outputs_json_and_rejects_missing_file(self):
        def run(argv: list[str]) -> str:
            out = io.StringIO()
            with (
                mock.patch.object(sys, "argv", ["parse_tools.py", *argv]),
                redirect_stdout(out),
            ):
                parse_tools.main()
            return out.getvalue()

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            nikto = tmp / "nikto.txt"
            nikto.write_text("+ Target IP: 10.0.0.10\n+ /admin: found\n", encoding="utf-8")
            gobuster = tmp / "gobuster.txt"
            gobuster.write_text("/admin (Status: 200) [Size: 10]\n", encoding="utf-8")
            headers = tmp / "headers.txt"
            headers.write_text("HTTP/1.1 200 OK\nServer: nginx\n", encoding="utf-8")
            xml = tmp / "scan.xml"
            xml.write_text(
                "<nmaprun><host><status state='up'/>"
                "<address addr='10.0.0.10' addrtype='ipv4'/></host></nmaprun>",
                encoding="utf-8",
            )

            self.assertEqual(json.loads(run(["nikto", "--file", str(nikto)]))["tool"], "nikto")
            self.assertEqual(json.loads(run(["gobuster", "--file", str(gobuster)]))["count"], 1)
            self.assertEqual(
                json.loads(run(["headers", "--file", str(headers)]))["tool"], "curl-headers"
            )

            dest = tmp / "out.json"
            stdout = run(["--out", str(dest), "nmap-xml", "--file", str(xml)])
            self.assertIn("[OK] JSON normalizado guardado en:", stdout)
            self.assertEqual(json.loads(dest.read_text(encoding="utf-8"))["host_count"], 1)

            with self.assertRaises(SystemExit) as ctx:
                run(["nikto", "--file", str(tmp / "no-existe.txt")])
            self.assertIn("No existe el archivo", str(ctx.exception))


class TestValidator(unittest.TestCase):
    GOOD = """# Informe

## 1. Resumen Ejecutivo
texto

## 2. Alcance y Metodología
texto

## 3. Matriz Resumen de Hallazgos
| ID | Título |
| --- | --- |
| FND-2026-003 | X |

## 4. Detalle Técnico de Hallazgos
- **Severidad:** High | **CVSS v3.1:** 7.3 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:L`)

## 5. Plan de Remediación Priorizado
texto

## 6. Índice de Evidencias
texto

## 7. Limitaciones y Exclusiones
texto

## 8. Anexo — Registros de contexto
texto

## 9. Historial de Versiones
texto
"""

    def _validate_text(self, text):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.md"
            p.write_text(text, encoding="utf-8")
            return validate(p)

    def test_valid_report(self):
        res = self._validate_text(self.GOOD)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["cvss_pairs_checked"], 1)

    def test_cvss_mismatch(self):
        bad = self.GOOD.replace("**CVSS v3.1:** 7.3", "**CVSS v3.1:** 9.9")
        res = self._validate_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("CVSS incoherente" in e for e in res["errors"]))

    def test_secret_and_internal_path(self):
        fake_token = "sk-or-" + "abcdefghijklmnopqrstuvwxyz012345"
        bad = self.GOOD + f"\n{fake_token}\n/home/kali/scan.txt\n"
        res = self._validate_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("secreto" in e.lower() for e in res["errors"]))
        self.assertTrue(any("Ruta interna" in e for e in res["errors"]))

    def test_severity_counts_consistency(self):
        base = self.GOOD.replace(
            "## 1. Resumen Ejecutivo\ntexto",
            "## 1. Resumen Ejecutivo\ntexto\n\n"
            "| **Crítica (9.0 - 10.0)** | 1 |\n"
            "| **Alta (7.0 - 8.9)** | 0 |\n\n"
            "- **Total de Hallazgos:** 1",
        ).replace(
            "| FND-2026-003 | X |",
            "| FND-2026-003 | X | a | **Critical** | 9.8 | open |",
        )
        res = self._validate_text(base)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["severity_counts_summary"].get("Critical"), 1)
        self.assertEqual(res["severity_counts_matrix"].get("Critical"), 1)

        bad = base.replace("**Crítica (9.0 - 10.0)** | 1", "**Crítica (9.0 - 10.0)** | 2")
        res_bad = self._validate_text(bad)
        self.assertFalse(res_bad["ok"])
        self.assertTrue(any("incoherente" in e for e in res_bad["errors"]))

    def test_total_mismatch_invalid_cvss_unreadable_db_and_bad_cve_source(self):
        base = self.GOOD.replace(
            "## 1. Resumen Ejecutivo\ntexto",
            "## 1. Resumen Ejecutivo\ntexto\n\n"
            "| **Crítica (9.0 - 10.0)** | 1 |\n\n"
            "- **Total de Hallazgos:** 5",
        ).replace(
            "| FND-2026-003 | X |",
            "| FND-2026-003 | X | a | **Critical** | 9.8 | open |",
        )
        res = self._validate_text(base)
        self.assertFalse(res["ok"])
        self.assertTrue(any("Total de hallazgos incoherente" in e for e in res["errors"]))

        bad_vector = self.GOOD.replace(
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:L",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:X",
        )
        res_vec = self._validate_text(bad_vector)
        self.assertFalse(res_vec["ok"])
        self.assertTrue(any("Vector CVSS inválido" in e for e in res_vec["errors"]))

        res_db = self._validate_text(self.GOOD)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.md"
            p.write_text(self.GOOD + "\nCVE-2024-9999\n", encoding="utf-8")
            unreadable = validate(p, db_path=str(Path(td) / "no-existe.db"))
            self.assertTrue(any("No se pudo abrir la BD" in e for e in unreadable["errors"]))

            db = Path(td) / "mini.db"
            conn = sqlite3.connect(db)
            conn.executescript(
                """
                CREATE TABLE engagements(id INTEGER PRIMARY KEY, code TEXT);
                CREATE TABLE findings(id INTEGER PRIMARY KEY, engagement_id INTEGER, finding_code TEXT);
                CREATE TABLE cve_references(
                    id INTEGER PRIMARY KEY, finding_id INTEGER, cve_id TEXT, verified_source TEXT
                );
                INSERT INTO engagements VALUES (1, 'ENG-X');
                INSERT INTO findings VALUES (1, 1, 'FND-2026-003');
                INSERT INTO cve_references VALUES (1, 1, 'CVE-2024-9999', 'blog');
                """
            )
            conn.commit()
            conn.close()
            bad_cve = validate(p, db_path=str(db), engagement_code="ENG-X")
            self.assertTrue(any("fuente de verificación no válida" in e for e in bad_cve["errors"]))

    def test_cli_text_output_valid_and_invalid(self):
        with tempfile.TemporaryDirectory() as td:
            good = Path(td) / "good.md"
            good.write_text(self.GOOD, encoding="utf-8")
            out = io.StringIO()
            with (
                mock.patch.object(sys, "argv", ["validate_report.py", "--file", str(good)]),
                redirect_stdout(out),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    validate_cli.main()
            self.assertEqual(ctx.exception.code, 0)
            self.assertIn("[OK] Informe válido", out.getvalue())

            bad = Path(td) / "bad.md"
            bad.write_text(self.GOOD.replace("## 9. Historial de Versiones", "## Otro"), encoding="utf-8")
            out = io.StringIO()
            with (
                mock.patch.object(sys, "argv", ["validate_report.py", "--file", str(bad)]),
                redirect_stdout(out),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    validate_cli.main()
            self.assertEqual(ctx.exception.code, 1)
            self.assertIn("[FAIL]", out.getvalue())

    def test_missing_section_and_unresolved(self):
        bad = (
            self.GOOD.replace("## 9. Historial de Versiones", "## Historial")
            + "\n{{ pendiente }}\n"
        )
        res = self._validate_text(bad)
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
