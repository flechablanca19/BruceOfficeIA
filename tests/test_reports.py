import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_scope as check_scope_cli  # noqa: E402
import close_engagement as close_cli  # noqa: E402
import generate_osint_report as osint_report  # noqa: E402
import generate_report as report  # noqa: E402
import validate_report as validate_cli  # noqa: E402
from init_db import init_database  # noqa: E402

SCHEMA = ROOT / "db" / "schema.sql"

GOOD_REPORT = """# Informe

## 1. Resumen Ejecutivo
texto

## 2. Alcance y Metodología
texto

## 3. Matriz Resumen de Hallazgos
| ID | Título |
| --- | --- |
| FND-001 | X |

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


def run_cli(main_func, argv: list[str]) -> tuple[int, str, str]:
    """Ejecuta ``main()`` capturando salida y convirtiendo ``SystemExit`` en código."""
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with (
        mock.patch.object(sys, "argv", ["prog", *argv]),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        try:
            main_func()
        except SystemExit as exc:
            if isinstance(exc.code, int):
                code = exc.code
            elif exc.code is not None:
                err.write(str(exc.code))
                code = 1
    return code, out.getvalue(), err.getvalue()


def make_db(tmp: Path, seed: bool = True) -> Path:
    db = tmp / "redteam.db"
    with redirect_stdout(io.StringIO()):
        init_database(db, SCHEMA, seed=seed)
    return db


class TestCheckScopeCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = make_db(self.tmp, seed=False)
        with sqlite3.connect(self.db) as conn:
            eng_id = conn.execute(
                "INSERT INTO engagements (code, client_name, start_date) VALUES ('ENG-T', 'Test', '2026-01-01')"
            ).lastrowid
            conn.execute(
                "INSERT INTO assets (engagement_id, identifier, asset_type) VALUES (?, '10.0.0.0/24', 'network')",
                (eng_id,),
            )

    def tearDown(self):
        self._tmp.cleanup()

    def test_allowed_target_returns_zero_and_json(self):
        code, out, _ = run_cli(
            check_scope_cli.main,
            ["--code", "ENG-T", "--target", "10.0.0.5", "--db", str(self.db)],
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["allowed"])
        self.assertEqual(payload["reason"], "ok")

    def test_out_of_scope_returns_two_and_quiet_silences(self):
        code, out, _ = run_cli(
            check_scope_cli.main,
            ["--code", "ENG-T", "--target", "10.9.9.9", "--db", str(self.db), "--quiet"],
        )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_batch_file_and_compact_output(self):
        targets = self.tmp / "targets.txt"
        targets.write_text("# comentario\n10.0.0.5\n10.9.9.9\n", encoding="utf-8")
        code, out, _ = run_cli(
            check_scope_cli.main,
            [
                "--code",
                "ENG-T",
                "--targets-file",
                str(targets),
                "--db",
                str(self.db),
                "--compact",
            ],
        )
        self.assertEqual(code, 2)
        self.assertEqual(len(out.strip().splitlines()), 1)
        payload = json.loads(out)
        self.assertFalse(payload["all_allowed"])
        self.assertEqual([r["allowed"] for r in payload["results"]], [True, False])

    def test_unknown_engagement_and_missing_db_return_three(self):
        code, _, err = run_cli(
            check_scope_cli.main,
            ["--code", "ENG-NOPE", "--target", "10.0.0.5", "--db", str(self.db)],
        )
        self.assertEqual(code, 3)
        self.assertIn("ENG-NOPE", err)

        code, _, err = run_cli(
            check_scope_cli.main,
            ["--code", "ENG-T", "--target", "10.0.0.5", "--db", str(self.tmp / "no.db")],
        )
        self.assertEqual(code, 3)
        self.assertIn("[ERROR]", err)

    def test_targets_file_stdin_missing_file_empty_and_arg_errors(self):
        with mock.patch.object(sys, "stdin", io.StringIO("# comentario\n10.0.0.5\n\n")):
            code, out, _ = run_cli(
                check_scope_cli.main,
                ["--code", "ENG-T", "--targets-file", "-", "--db", str(self.db)],
            )
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["all_allowed"])

        code, _, err = run_cli(
            check_scope_cli.main,
            [
                "--code",
                "ENG-T",
                "--targets-file",
                str(self.tmp / "nope.txt"),
                "--db",
                str(self.db),
            ],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("No existe el archivo de objetivos", err)

        empty = self.tmp / "empty.txt"
        empty.write_text("# solo comentario\n\n", encoding="utf-8")
        code, _, err = run_cli(
            check_scope_cli.main,
            ["--code", "ENG-T", "--targets-file", str(empty), "--db", str(self.db)],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("No hay objetivos", err)

        code, _, err = run_cli(
            check_scope_cli.main,
            ["--code", "ENG-T", "--db", str(self.db)],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("--target", err)

        code, _, err = run_cli(
            check_scope_cli.main,
            [
                "--code",
                "ENG-T",
                "--target",
                "10.0.0.5",
                "--targets-file",
                "-",
                "--db",
                str(self.db),
            ],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("no ambos", err)


class TestGenerateReport(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = make_db(self.tmp, seed=True)
        self.out = self.tmp / "reports"

    def tearDown(self):
        self._tmp.cleanup()

    def test_generate_markdown_register_and_validate(self):
        code, out, err = run_cli(
            report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--no-pdf",
                "--register",
                "--notes",
                "Prueba unitaria",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Markdown generado", out)
        md_files = list(self.out.glob("reporte_ENG-2026-001_*_v1.0.md"))
        self.assertEqual(len(md_files), 1)
        md_path = md_files[0]
        sidecar = self.out / f"{md_path.name}.sha256"
        self.assertTrue(sidecar.is_file())
        self.assertIn(hashlib.sha256(md_path.read_bytes()).hexdigest(), sidecar.read_text())

        validation = validate_cli.validate(md_path, str(self.db), "ENG-2026-001")
        self.assertTrue(validation["ok"], validation["errors"])

        with sqlite3.connect(self.db) as conn:
            versions = conn.execute(
                "SELECT report_format, version, sha256, generator FROM report_versions"
            ).fetchall()
            log = conn.execute(
                "SELECT agent_name, approved_by_user FROM agent_logs WHERE action_summary LIKE '[INFORME v1.0]%'"
            ).fetchone()
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0][0:2], ("md", "1.0"))
        self.assertEqual(versions[0][2], hashlib.sha256(md_path.read_bytes()).hexdigest())
        self.assertEqual(versions[0][3], "scripts/generate_report.py")
        self.assertEqual(log, ("reporting-engineer", 1))

    def test_generate_html_export_and_register(self):
        code, out, err = run_cli(
            report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--no-pdf",
                "--html",
                "--register",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("HTML generado", out)
        html_files = list(self.out.glob("reporte_ENG-2026-001_*_v1.0.html"))
        self.assertEqual(len(html_files), 1)
        content = html_files[0].read_text(encoding="utf-8")
        self.assertIn("<!DOCTYPE html>", content)
        self.assertIn("<style>", content)
        self.assertIn("Resumen Ejecutivo", content)
        sidecar = self.out / f"{html_files[0].name}.sha256"
        self.assertTrue(sidecar.is_file())
        with sqlite3.connect(self.db) as conn:
            formats = {r[0] for r in conn.execute("SELECT report_format FROM report_versions")}
        self.assertEqual(formats, {"md", "html"})

    def test_asset_filter_summary_and_limitations_files(self):
        summary = self.tmp / "summary.md"
        summary.write_text("Resumen personalizado de prueba.", encoding="utf-8")
        limitations = self.tmp / "limits.md"
        limitations.write_text("Limitaciones personalizadas.", encoding="utf-8")
        code, out, err = run_cli(
            report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--asset-id",
                "1",
                "--out-dir",
                str(self.out),
                "--no-pdf",
                "--summary-file",
                str(summary),
                "--limitations-file",
                str(limitations),
            ],
        )
        self.assertEqual(code, 0, err)
        content = next(self.out.glob("reporte_ENG-2026-001_*_v1.0.md")).read_text(encoding="utf-8")
        self.assertIn("Resumen personalizado de prueba.", content)
        self.assertIn("Limitaciones personalizadas.", content)
        self.assertIn("asset #1", content)

    def test_context_findings_are_excluded_by_default(self):
        with sqlite3.connect(self.db) as conn:
            conn.execute("""
                INSERT INTO findings (engagement_id, asset_id, finding_code, title, severity, description)
                VALUES (1, 1, 'FND-CTX', 'Contexto fase 1', 'Info', 'Registro de contexto sin vulnerabilidad confirmada')
                """)
        code, _, err = run_cli(
            report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--no-pdf",
            ],
        )
        self.assertEqual(code, 0)
        self.assertIn("excluidos", err)

        other = self.tmp / "reports-ctx"
        code, _, err = run_cli(
            report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--out-dir",
                str(other),
                "--no-pdf",
                "--include-context-findings",
            ],
        )
        self.assertEqual(code, 0, err)
        content = next(other.glob("reporte_ENG-2026-001_*_v1.0.md")).read_text(encoding="utf-8")
        self.assertIn("FND-CTX", content)

    def test_unknown_engagement_and_asset_are_rejected(self):
        common = ["--db", str(self.db), "--out-dir", str(self.out), "--no-pdf"]
        code, _, err = run_cli(report.main, ["--code", "ENG-NOPE", *common])
        self.assertNotEqual(code, 0)
        self.assertIn("ENG-NOPE", err)

        code, _, err = run_cli(
            report.main, ["--code", "ENG-2026-001", "--asset-id", "999", *common]
        )
        self.assertNotEqual(code, 0)
        self.assertIn("999", err)

        code, _, _ = run_cli(
            report.main,
            ["--code", "ENG-2026-001", "--db", str(self.tmp / "no.db"), "--no-pdf"],
        )
        self.assertNotEqual(code, 0)

    def test_helpers_edge_cases_and_export_formats(self):
        self.assertEqual(
            report.calculate_overall_risk({"Critical": 0, "High": 0, "Medium": 0, "Low": 0}),
            "INFORMATIVO",
        )
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "empty.db"
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            try:
                self.assertEqual(report._safe_optional_rows(conn, "SELECT * FROM no_existe"), [])
                finding = {"title": "T|itulo", "cvss_score": None}
                cves = [
                    {"component": "a|b", "cvss_score": 7.3},
                    {"component": None, "cvss_score": None},
                ]
                enriched = report._enrich_finding(finding, [], cves)
                self.assertEqual(enriched["title_md"], "T\\|itulo")
                self.assertEqual(enriched["cvss_display"], "N/A")
                self.assertEqual(enriched["cve_refs"][0]["component_md"], "a\\|b")
                self.assertEqual(enriched["cve_refs"][0]["cvss_display"], "7.3")
                self.assertEqual(enriched["cve_refs"][1]["component_md"], "N/A")
                self.assertEqual(enriched["cve_refs"][1]["cvss_display"], "N/A")

                self.assertIn("Sin plan de remediación", report.build_remediation_plan([]))
                long_finding = {
                    "severity": "Low",
                    "cvss_display": "3.1",
                    "finding_code": "FND-1",
                    "title": "T",
                    "asset_identifier": "10.0.0.1",
                    "remediation": "x" * 500,
                }
                self.assertIn("…", report.build_remediation_plan([long_finding]))

                pdf = Path(td) / "out.pdf"
                report.export_to_pdf("# T\n\ntexto", pdf)
                self.assertTrue(pdf.is_file())
                html = Path(td) / "out.html"
                report.export_to_html("# T\n\ntexto", html)
                self.assertIn("<!DOCTYPE html>", html.read_text(encoding="utf-8"))

                with mock.patch.dict(sys.modules, {"markdown": None}):
                    with self.assertRaises(RuntimeError):
                        report.export_to_html("x", Path(td) / "a.html")
                    with self.assertRaises(RuntimeError):
                        report.export_to_pdf("x", Path(td) / "a.pdf")
            finally:
                conn.close()

    def test_fetch_data_with_cves_and_authorizations(self):
        with sqlite3.connect(self.db) as conn:
            finding_id = conn.execute("SELECT id FROM findings ORDER BY id LIMIT 1").fetchone()[0]
            conn.execute(
                """
                INSERT INTO cve_references (
                    finding_id, cve_id, component, verified_source, cvss_score
                ) VALUES (?, 'CVE-2024-1234', 'a|b', 'NVD', 7.5)
                """,
                (finding_id,),
            )
            for auth_code, classes in (("AUTH-OK", '["L1","L2"]'), ("AUTH-BAD", "{no-json")):
                conn.execute(
                    """
                    INSERT INTO authorizations (
                        auth_code, engagement_id, asset_id, target, target_classes,
                        allowed_tools, scope_summary, approval_ref, valid_from, valid_until,
                        body_sha256, status
                    ) VALUES (?, 1, 1, '192.168.56.101', ?, 'nmap', 'Prueba', 'Ref',
                              '2026-01-01T00:00:00Z', '2999-01-01T00:00:00Z', ?, 'active')
                    """,
                    (auth_code, classes, "0" * 64),
                )
        data = report.fetch_engagement_data(str(self.db), "ENG-2026-001")
        first = data["findings"][0]
        self.assertEqual(len(first["cve_refs"]), 1)
        self.assertEqual(first["cve_refs"][0]["component_md"], "a\\|b")
        classes = {a["auth_code"]: a["target_classes"] for a in data["authorizations"]}
        self.assertEqual(classes, {"AUTH-OK": "L1, L2", "AUTH-BAD": ""})

    def test_pdf_output_sanitize_warning_and_export_errors(self):
        code, out, err = run_cli(
            report.main,
            ["--code", "ENG-2026-001", "--db", str(self.db), "--out-dir", str(self.out)],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("PDF generado", out)
        self.assertEqual(len(list(self.out.glob("reporte_ENG-2026-001_*_v1.0.pdf"))), 1)

        with sqlite3.connect(self.db) as conn:
            conn.execute(
                """
                INSERT INTO findings (
                    engagement_id, asset_id, finding_code, title, severity, description, remediation
                ) VALUES (
                    1, 1, 'FND-PATH', 'Ruta', 'Low',
                    'ver /home/kali/scan.txt', 'revisar /home/kali/scan.txt'
                )
                """
            )
        out_path = self.tmp / "reports-path"
        code, _, err = run_cli(
            report.main,
            ["--code", "ENG-2026-001", "--db", str(self.db), "--out-dir", str(out_path), "--no-pdf"],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("ruta(s) interna(s) redactada(s)", err)

        out_pdf_err = self.tmp / "reports-pdf-err"
        with mock.patch.object(report, "export_to_pdf", side_effect=RuntimeError("sin weasyprint")):
            code, _, err = run_cli(
                report.main,
                ["--code", "ENG-2026-001", "--db", str(self.db), "--out-dir", str(out_pdf_err)],
            )
        self.assertNotEqual(code, 0)
        self.assertIn("sin weasyprint", err)

        out_html_err = self.tmp / "reports-html-err"
        with mock.patch.object(report, "export_to_html", side_effect=RuntimeError("sin markdown")):
            code, _, err = run_cli(
                report.main,
                [
                    "--code",
                    "ENG-2026-001",
                    "--db",
                    str(self.db),
                    "--out-dir",
                    str(out_html_err),
                    "--no-pdf",
                    "--html",
                ],
            )
        self.assertNotEqual(code, 0)
        self.assertIn("sin markdown", err)


class TestGenerateOsintReport(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = make_db(self.tmp, seed=True)
        self.out = self.tmp / "reports"
        raw = self.tmp / "raw.json"
        raw.write_text('{"ok": true}', encoding="utf-8")
        self.raw_sha = hashlib.sha256(raw.read_bytes()).hexdigest()
        with sqlite3.connect(self.db) as conn:
            source_id = conn.execute(
                """
                INSERT INTO osint_sources (
                    engagement_id, asset_id, source_name, source_url, query, source_type,
                    retrieved_at, raw_file_path, raw_sha256, confidence, notes
                ) VALUES (1, 1, 'rdap', 'https://rdap.org/ip/192.168.56.101', '192.168.56.101',
                          'passive', '2026-01-01T00:00:00Z', 'evidence/osint/raw.json', ?, 'high', 'ok')
                """,
                (self.raw_sha,),
            ).lastrowid
            conn.execute(
                """
                INSERT INTO osint_findings (
                    source_id, engagement_id, asset_id, category, claim, value, confidence, verified
                ) VALUES (?, 1, 1, 'registro', 'Registro RDAP del rango', 'NET-1', 'high', 0)
                """,
                (source_id,),
            )

    def tearDown(self):
        self._tmp.cleanup()

    def test_generate_osint_report_and_register(self):
        code, out, err = run_cli(
            osint_report.main,
            [
                "--code",
                "ENG-2026-001",
                "--asset-id",
                "1",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--no-pdf",
                "--register",
                "--notes",
                "OSINT prueba",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Markdown OSINT generado", out)
        md_files = list(self.out.glob("osint_ENG-2026-001_*_v1.0.md"))
        self.assertEqual(len(md_files), 1)
        content = md_files[0].read_text(encoding="utf-8")
        self.assertIn("rdap", content)
        self.assertIn("Registro RDAP del rango", content)
        self.assertTrue((self.out / f"{md_files[0].name}.sha256").is_file())

        with sqlite3.connect(self.db) as conn:
            version = conn.execute(
                "SELECT report_format, generator FROM report_versions WHERE generator = 'scripts/generate_osint_report.py'"
            ).fetchone()
            log = conn.execute(
                "SELECT result FROM agent_logs WHERE result = 'osint_report_generated'"
            ).fetchone()
        self.assertEqual(version, ("md", "scripts/generate_osint_report.py"))
        self.assertEqual(log, ("osint_report_generated",))

    def test_osint_report_rejects_foreign_asset(self):
        code, _, err = run_cli(
            osint_report.main,
            [
                "--code",
                "ENG-2026-001",
                "--asset-id",
                "999",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--no-pdf",
            ],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("999", err)

    def test_missing_db_and_no_sources_warning(self):
        code, _, err = run_cli(
            osint_report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.tmp / "no.db"),
                "--out-dir",
                str(self.out),
                "--no-pdf",
            ],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("No existe la base de datos", err)

        empty_db = self.tmp / "empty.db"
        with redirect_stdout(io.StringIO()):
            init_database(empty_db, SCHEMA, seed=True)
        code, _, err = run_cli(
            osint_report.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(empty_db),
                "--out-dir",
                str(self.tmp / "out-empty"),
                "--no-pdf",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("No hay fuentes OSINT", err)

    def test_authorization_lines_and_sanitize_warning(self):
        with sqlite3.connect(self.db) as conn:
            for auth_code, classes in (("AUTH-OK", '["L1","L2"]'), ("AUTH-BAD", "{no-json")):
                conn.execute(
                    """
                    INSERT INTO authorizations (
                        auth_code, engagement_id, asset_id, target, target_classes,
                        allowed_tools, scope_summary, approval_ref, valid_from, valid_until,
                        body_sha256, status
                    ) VALUES (?, 1, 1, '192.168.56.101', ?, 'nmap', 'OSINT', 'Ref',
                              '2026-01-01T00:00:00Z', '2999-01-01T00:00:00Z', ?, 'active')
                    """,
                    (auth_code, classes, "0" * 64),
                )
            conn.execute("UPDATE osint_findings SET value = '/home/kali/scan.txt'")
        code, _, err = run_cli(
            osint_report.main,
            [
                "--code",
                "ENG-2026-001",
                "--asset-id",
                "1",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--no-pdf",
            ],
        )
        self.assertEqual(code, 0, err)
        md = next(self.out.glob("osint_ENG-2026-001_*_v1.0.md")).read_text(encoding="utf-8")
        self.assertIn("AUTH-OK", md)
        self.assertIn("L1, L2", md)
        self.assertIn("AUTH-BAD", md)
        self.assertNotIn("/home/kali", md)
        self.assertIn("ruta(s) interna(s) redactada(s)", err)

    def test_pdf_output(self):
        code, out, err = run_cli(
            osint_report.main,
            [
                "--code",
                "ENG-2026-001",
                "--asset-id",
                "1",
                "--db",
                str(self.db),
                "--out-dir",
                str(self.out),
                "--register",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("PDF OSINT generado", out)
        self.assertEqual(len(list(self.out.glob("osint_ENG-2026-001_*_v1.0.pdf"))), 1)


class TestCloseEngagementCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = make_db(self.tmp, seed=True)
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                """
                INSERT INTO authorizations (
                    auth_code, engagement_id, asset_id, target, target_classes,
                    allowed_tools, scope_summary, approval_ref, valid_from, valid_until,
                    body_sha256, status
                ) VALUES ('AUTH-TEST-1', 1, 1, '192.168.56.101', '["L1"]', 'nmap',
                          'Prueba', 'Ref test', '2026-01-01T00:00:00Z',
                          '2999-01-01T00:00:00Z', ?, 'active')
                """,
                ("0" * 64,),
            )

    def tearDown(self):
        self._tmp.cleanup()

    def test_end_date_before_start_date_is_rejected(self):
        code, _, err = run_cli(
            close_cli.main,
            ["--code", "ENG-2026-001", "--db", str(self.db), "--end-date", "2000-01-01"],
        )
        self.assertNotEqual(code, 0)
        self.assertIn("anterior a start_date", err)

    def test_dry_run_then_apply(self):
        code, out, err = run_cli(
            close_cli.main,
            ["--code", "ENG-2026-001", "--db", str(self.db), "--end-date", "2026-12-20"],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("DRY-RUN", out)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT status FROM engagements WHERE code = 'ENG-2026-001'"
                ).fetchone()[0],
                "reporting",
            )
            self.assertEqual(
                conn.execute("SELECT status FROM authorizations").fetchone()[0], "active"
            )

        code, out, err = run_cli(
            close_cli.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--end-date",
                "2026-12-20",
                "--apply",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("[OK]", out)
        with sqlite3.connect(self.db) as conn:
            eng = conn.execute(
                "SELECT status, end_date FROM engagements WHERE code = 'ENG-2026-001'"
            ).fetchone()
            auth = conn.execute("SELECT status FROM authorizations").fetchone()[0]
            log = conn.execute(
                "SELECT agent_name, action_summary FROM agent_logs WHERE action_summary LIKE '[CIERRE-ENGAGEMENT]%'"
            ).fetchone()
        self.assertEqual(eng, ("closed", "2026-12-20"))
        self.assertEqual(auth, "revoked")
        self.assertEqual(log[0], "operations-director")
        self.assertIn("0 expired, 1 revoked", log[1])

        code, out, _ = run_cli(
            close_cli.main,
            [
                "--code",
                "ENG-2026-001",
                "--db",
                str(self.db),
                "--end-date",
                "2026-12-20",
                "--apply",
            ],
        )
        self.assertEqual(code, 0)
        self.assertIn("ya estaba cerrado", out)

    def test_invalid_end_date_and_unknown_code(self):
        code, _, _ = run_cli(
            close_cli.main,
            ["--code", "ENG-2026-001", "--db", str(self.db), "--end-date", "20-12-2026"],
        )
        self.assertNotEqual(code, 0)
        code, _, err = run_cli(close_cli.main, ["--code", "ENG-NOPE", "--db", str(self.db)])
        self.assertNotEqual(code, 0)
        self.assertIn("ENG-NOPE", err)


    def test_apply_failure_rolls_back(self):
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "CREATE TRIGGER fail_close BEFORE UPDATE ON engagements "
                "BEGIN SELECT RAISE(ABORT, 'fallo simulado'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            run_cli(
                close_cli.main,
                [
                    "--code",
                    "ENG-2026-001",
                    "--db",
                    str(self.db),
                    "--end-date",
                    "2026-12-20",
                    "--apply",
                ],
            )
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(
                conn.execute("SELECT status FROM authorizations").fetchone()[0], "active"
            )
            self.assertEqual(
                conn.execute(
                    "SELECT status FROM engagements WHERE code = 'ENG-2026-001'"
                ).fetchone()[0],
                "reporting",
            )


class TestValidateReportCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = make_db(self.tmp, seed=True)
        self.good = self.tmp / "good.md"
        self.good.write_text(GOOD_REPORT, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_json_output_and_exit_zero(self):
        code, out, _ = run_cli(
            validate_cli.main,
            ["--file", str(self.good), "--db", str(self.db), "--code", "ENG-2026-001", "--json"],
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["findings_referenced"], ["FND-001"])

    def test_missing_file_returns_error(self):
        code, _, err = run_cli(validate_cli.main, ["--file", str(self.tmp / "nope.md")])
        self.assertNotEqual(code, 0)
        self.assertIn("No existe el archivo", err)

    def test_db_reference_checks(self):
        missing = self.tmp / "missing.md"
        missing.write_text(
            GOOD_REPORT.replace("FND-001", "FND-999") + "\nCVE-2024-9999\n", encoding="utf-8"
        )
        code, out, _ = run_cli(
            validate_cli.main,
            ["--file", str(missing), "--db", str(self.db), "--code", "ENG-2026-001", "--json"],
        )
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("FND-999" in e for e in payload["errors"]))
        self.assertTrue(any("CVE-2024-9999" in w for w in payload["warnings"]))

        strict_code, strict_out, _ = run_cli(
            validate_cli.main,
            [
                "--file",
                str(missing),
                "--db",
                str(self.db),
                "--code",
                "ENG-2026-001",
                "--strict",
                "--json",
            ],
        )
        self.assertEqual(strict_code, 1)
        self.assertTrue(any("CVE-2024-9999" in e for e in json.loads(strict_out)["errors"]))

    def test_db_validation_reports_unknown_engagement(self):
        code, out, _ = run_cli(
            validate_cli.main,
            ["--file", str(self.good), "--db", str(self.db), "--code", "ENG-NOPE", "--json"],
        )
        self.assertEqual(code, 1)
        self.assertTrue(any("ENG-NOPE" in e for e in json.loads(out)["errors"]))


if __name__ == "__main__":
    unittest.main()
