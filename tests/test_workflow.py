import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import authorize  # noqa: E402
import run_evidence  # noqa: E402
import verify_evidence  # noqa: E402
from init_db import init_database  # noqa: E402

SCHEMA = ROOT / "db" / "schema.sql"
CODE = "ENG-TEST-001"
TARGET = "10.0.0.10"
TOOL = "echo"


def _make_db(tmp: Path) -> tuple[Path, int, int]:
    db = tmp / "redteam.db"
    with redirect_stdout(io.StringIO()):
        init_database(db, SCHEMA, seed=False)
    with sqlite3.connect(db) as conn:
        cur = conn.execute(
            "INSERT INTO engagements (code, client_name, scope_summary, start_date) VALUES (?, ?, ?, ?)",
            (CODE, "Cliente Prueba", "Laboratorio", "2026-01-01"),
        )
        eng_id = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO assets (engagement_id, identifier, asset_type, os_or_stack) VALUES (?, ?, 'ip', 'Linux')",
            (eng_id, TARGET),
        )
        asset_id = cur.lastrowid
    return db, eng_id, asset_id


def _authorize(
    db: Path,
    *,
    code: str = CODE,
    target: str = TARGET,
    classes: str = "L1,L2",
    tools: str = TOOL,
    valid_hours: int = 1,
) -> dict:
    args = Namespace(
        db=str(db),
        code=code,
        target=target,
        classes=classes,
        tools=tools,
        scope="Prueba automatizada",
        approval_ref="Test unitario",
        valid_hours=valid_hours,
    )
    return authorize.create_authorization(args)


def _invoke_evidence(
    db: Path,
    auth_code: str,
    out_root: Path,
    *,
    code: str = CODE,
    target: str = TARGET,
    tool: str = TOOL,
    command: list[str] | None = None,
    timeout: str = "5",
    propagate: bool = False,
) -> tuple[int, str, str]:
    argv = [
        "run_evidence.py",
        "--db",
        str(db),
        "--code",
        code,
        "--auth",
        auth_code,
        "--target",
        target,
        "--tool",
        tool,
        "--out-root",
        str(out_root),
        "--timeout",
        timeout,
    ]
    if propagate:
        argv.append("--propagate-exit")
    argv.extend(command if command is not None else ["--", "echo", "prueba"])
    out, err = io.StringIO(), io.StringIO()
    exit_code = 0
    with (
        mock.patch.object(sys, "argv", argv),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        try:
            run_evidence.main()
        except SystemExit as exc:
            exit_code = exc.code if isinstance(exc.code, int) else 1
    return exit_code, out.getvalue(), err.getvalue()


class TestAuthorizationAndEvidenceFlow(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db, self.eng_id, self.asset_id = _make_db(self.tmp)
        self.out_root = self.tmp / "evidence"

    def tearDown(self):
        self._tmp.cleanup()

    def test_authorize_creates_manifest_with_matching_hash(self):
        result = _authorize(self.db)
        self.assertTrue(result["auth_code"].startswith("AUTH-"))
        self.assertEqual(result["asset_id"], self.asset_id)
        self.assertEqual(result["classes"], ["L1", "L2"])
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            auth = conn.execute(
                "SELECT * FROM authorizations WHERE auth_code = ?", (result["auth_code"],)
            ).fetchone()
            manifest = conn.execute(
                "SELECT * FROM scope_manifests WHERE authorization_id = ?", (auth["id"],)
            ).fetchone()
        self.assertEqual(auth["status"], "active")
        self.assertEqual(auth["body_sha256"], manifest["manifest_sha256"])
        self.assertEqual(
            manifest["manifest_sha256"],
            hashlib.sha256(manifest["manifest_json"].encode("utf-8")).hexdigest(),
        )

    def test_authorize_out_of_scope_is_denied(self):
        with self.assertRaises(SystemExit) as ctx:
            _authorize(self.db, target="10.0.0.99")
        self.assertNotEqual(ctx.exception.code, 0)

    def test_authorize_invalid_classes_and_validity(self):
        with self.assertRaises(SystemExit):
            _authorize(self.db, classes="L9")
        with self.assertRaises(SystemExit):
            _authorize(self.db, valid_hours=73)
        with self.assertRaises(SystemExit):
            _authorize(self.db, valid_hours=0)

    def test_authorize_defaults_and_csv_parsing(self):
        self.assertEqual(authorize._parse_csv(""), [])
        self.assertEqual(authorize._parse_csv(" nmap, , curl "), ["nmap", "curl"])
        args = Namespace(
            db=str(self.db),
            code=CODE,
            target=TARGET,
            classes="l1",
            tools="",
            scope="",
            approval_ref="Ref de prueba",
            valid_hours=2,
        )
        result = authorize.create_authorization(args)
        self.assertEqual(result["classes"], ["L1"])
        self.assertIsNone(result["allowed_tools"])
        with sqlite3.connect(self.db) as conn:
            row = conn.execute(
                "SELECT scope_summary, allowed_tools FROM authorizations WHERE auth_code = ?",
                (result["auth_code"],),
            ).fetchone()
        self.assertEqual(row, ("Laboratorio", None))

    def test_authorize_list_filters_by_code_and_revoke_unknown_fails(self):
        first = _authorize(self.db)["auth_code"]
        second = _authorize(self.db)["auth_code"]
        out = io.StringIO()
        with redirect_stdout(out):
            authorize.list_authorizations(Namespace(db=str(self.db), code=None))
        everything = json.loads(out.getvalue())
        self.assertEqual({a["auth_code"] for a in everything}, {first, second})

        out = io.StringIO()
        with redirect_stdout(out):
            authorize.list_authorizations(Namespace(db=str(self.db), code=CODE))
        filtered = json.loads(out.getvalue())
        self.assertEqual({a["auth_code"] for a in filtered}, {first, second})
        self.assertEqual(filtered[0]["engagement_code"], CODE)

        with self.assertRaises(SystemExit):
            authorize.revoke_authorization(Namespace(db=str(self.db), revoke="AUTH-NOPE"))

    def test_authorize_cli_list_revoke_and_missing_args(self):
        def run(argv: list[str]) -> tuple[str, str]:
            out, err = io.StringIO(), io.StringIO()
            with (
                mock.patch.object(sys, "argv", ["authorize.py", "--db", str(self.db), *argv]),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                authorize.main()
            return out.getvalue(), err.getvalue()

        with self.assertRaises(SystemExit) as ctx:
            run([])
        self.assertIn("Faltan argumentos", str(ctx.exception))

        out, err = run(
            [
                "--code",
                CODE,
                "--target",
                TARGET,
                "--classes",
                "L1",
                "--tools",
                TOOL,
                "--approval-ref",
                "CLI",
            ]
        )
        created = json.loads(out)
        self.assertTrue(created["auth_code"].startswith("AUTH-"))
        self.assertIn("Autorización emitida", err)

        out, _ = run(["--list", "--code", CODE])
        listed = json.loads(out)
        self.assertEqual([a["auth_code"] for a in listed], [created["auth_code"]])

        out, _ = run(["--revoke", created["auth_code"]])
        self.assertIn("Autorización revocada", out)
        with sqlite3.connect(self.db) as conn:
            status = conn.execute(
                "SELECT status FROM authorizations WHERE auth_code = ?",
                (created["auth_code"],),
            ).fetchone()[0]
        self.assertEqual(status, "revoked")

    def test_run_and_verify_happy_path(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, stdout, _ = _invoke_evidence(
            self.db, auth_code, self.out_root, command=["--", "echo", "hola"]
        )
        self.assertEqual(code, 0)
        result = json.loads(stdout)
        self.assertEqual(result["exit_code"], 0)
        manifest_path = Path(result["manifest_path"])
        self.assertTrue(manifest_path.is_file())
        self.assertEqual(
            result["manifest_sha256"], hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        )
        self.assertEqual(Path(result["stdout_path"]).read_text(encoding="utf-8"), "hola\n")

        report = verify_evidence.verify(str(self.db))
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(len(report["evidence_runs"]), 1)
        self.assertEqual(report["evidence_runs"][0]["status"], "ok")

        with sqlite3.connect(self.db) as conn:
            run_row = conn.execute(
                "SELECT run_id, tool, target, exit_code FROM evidence_runs"
            ).fetchone()
            log_row = conn.execute(
                "SELECT agent_name, approved_by_user FROM agent_logs WHERE agent_name = 'penetration-tester'"
            ).fetchone()
        self.assertEqual(run_row[1:], (TOOL, TARGET, 0))
        self.assertEqual(log_row, ("penetration-tester", 1))

    def test_secret_in_command_is_redacted_in_metadata(self):
        auth_code = _authorize(self.db)["auth_code"]
        token = "sk-or-" + "abcdefghijklmnopqrstuvwxyz012345"
        code, stdout, _ = _invoke_evidence(
            self.db, auth_code, self.out_root, command=["--", "echo", token]
        )
        self.assertEqual(code, 0)
        result = json.loads(stdout)
        meta = json.loads(
            (Path(result["manifest_path"]).parent / "meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(meta["command_argv"], ["echo", "<REDACTED>"])
        self.assertIn("<REDACTED>", meta["command"])
        self.assertNotIn(token, meta["command"])
        self.assertTrue(meta["command_redacted"])
        with sqlite3.connect(self.db) as conn:
            stored = conn.execute("SELECT command FROM evidence_runs").fetchone()[0]
            logged = conn.execute(
                "SELECT command FROM agent_logs WHERE agent_name = 'penetration-tester'"
            ).fetchone()[0]
        self.assertEqual(stored, meta["command"])
        self.assertEqual(logged, meta["command"])

    def test_revoked_authorization_is_denied(self):
        auth_code = _authorize(self.db)["auth_code"]
        with redirect_stdout(io.StringIO()):
            authorize.revoke_authorization(Namespace(db=str(self.db), revoke=auth_code))
        code, _, err = _invoke_evidence(self.db, auth_code, self.out_root)
        self.assertEqual(code, 4)
        self.assertIn("revocada", err)

    def test_expired_authorization_is_denied_and_marked_expired(self):
        auth_code = _authorize(self.db)["auth_code"]
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "UPDATE authorizations SET valid_until = '2000-01-01T00:00:00Z' WHERE auth_code = ?",
                (auth_code,),
            )
        code, _, err = _invoke_evidence(self.db, auth_code, self.out_root)
        self.assertEqual(code, 4)
        self.assertIn("expirada", err)
        with sqlite3.connect(self.db) as conn:
            status = conn.execute(
                "SELECT status FROM authorizations WHERE auth_code = ?", (auth_code,)
            ).fetchone()[0]
        self.assertEqual(status, "expired")

    def test_target_outside_authorization_is_denied(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, _, err = _invoke_evidence(self.db, auth_code, self.out_root, target="10.0.0.99")
        self.assertEqual(code, 4)
        self.assertIn("no coincide", err)

    def test_tool_not_allowed_is_denied(self):
        auth_code = _authorize(self.db, tools="nmap")["auth_code"]
        code, _, err = _invoke_evidence(self.db, auth_code, self.out_root)
        self.assertEqual(code, 4)
        self.assertIn("no permitida", err)

    def test_unknown_authorization_is_denied(self):
        code, _, err = _invoke_evidence(self.db, "AUTH-NOPE", self.out_root)
        self.assertEqual(code, 4)
        self.assertIn("No existe la autorización", err)

    def test_authorization_from_other_engagement_is_denied(self):
        auth_code = _authorize(self.db)["auth_code"]
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "UPDATE authorizations SET engagement_id = 999 WHERE auth_code = ?", (auth_code,)
            )
        code, _, err = _invoke_evidence(self.db, auth_code, self.out_root)
        self.assertEqual(code, 4)
        self.assertIn("no pertenece al engagement", err)

    def test_authorization_target_outside_current_asset_is_denied(self):
        auth_code = _authorize(self.db)["auth_code"]
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "UPDATE assets SET identifier = '10.9.9.9' WHERE id = ?", (self.asset_id,)
            )
        code, _, err = _invoke_evidence(self.db, auth_code, self.out_root)
        self.assertEqual(code, 4)
        self.assertIn("fuera del activo autorizado", err)

    def test_missing_command_is_rejected(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, _, _ = _invoke_evidence(self.db, auth_code, self.out_root, command=[])
        self.assertEqual(code, 1)

    def test_command_timeout_is_recorded_with_exit_124(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, stdout, _ = _invoke_evidence(
            self.db,
            auth_code,
            self.out_root,
            command=["--", "sleep", "2"],
            timeout="1",
        )
        self.assertEqual(code, 0)
        result = json.loads(stdout)
        self.assertEqual(result["exit_code"], 124)
        self.assertIn("[TIMEOUT]", Path(result["stderr_path"]).read_text(encoding="utf-8"))

    def test_propagate_exit_returns_tool_exit_code(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, _, _ = _invoke_evidence(
            self.db,
            auth_code,
            self.out_root,
            command=["--", "sh", "-c", "exit 3"],
            propagate=True,
        )
        self.assertEqual(code, 3)

    def test_missing_executable_is_denied(self):
        auth_code = _authorize(self.db, tools="missingtool")["auth_code"]
        code, _, err = _invoke_evidence(
            self.db,
            auth_code,
            self.out_root,
            tool="missingtool",
            command=["--", "/nonexistent/bruce-test-command"],
        )
        self.assertEqual(code, 3)
        self.assertIn("No se encontró el ejecutable", err)

    def test_tampered_evidence_file_is_detected(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, stdout, _ = _invoke_evidence(
            self.db, auth_code, self.out_root, command=["--", "echo", "original"]
        )
        self.assertEqual(code, 0)
        stdout_path = Path(json.loads(stdout)["stdout_path"])
        stdout_path.write_text("manipulado\n", encoding="utf-8")

        report = verify_evidence.verify(str(self.db))
        self.assertFalse(report["ok"])
        self.assertEqual(report["evidence_runs"][0]["status"], "file_mismatch")
        self.assertTrue(any("stdout.txt" in e for e in report["errors"]))

    def test_tampered_manifest_is_detected(self):
        auth_code = _authorize(self.db)["auth_code"]
        code, stdout, _ = _invoke_evidence(self.db, auth_code, self.out_root)
        self.assertEqual(code, 0)
        manifest_path = Path(json.loads(stdout)["manifest_path"])
        manifest_path.write_text(manifest_path.read_text(encoding="utf-8") + " ", encoding="utf-8")

        report = verify_evidence.verify(str(self.db))
        self.assertFalse(report["ok"])
        self.assertEqual(report["evidence_runs"][0]["status"], "manifest_mismatch")
        self.assertTrue(any("manifest_sha256" in e for e in report["errors"]))

    def test_verify_evidences_and_report_versions(self):
        with sqlite3.connect(self.db) as conn:
            cur = conn.execute(
                """
                INSERT INTO findings (engagement_id, asset_id, finding_code, title, severity, description)
                VALUES (?, ?, 'FND-T1', 'Hallazgo de prueba', 'Low', 'Descripción')
                """,
                (self.eng_id, self.asset_id),
            )
            finding_id = cur.lastrowid
        ev_file = self.tmp / "evidencia.txt"
        ev_file.write_text("evidencia", encoding="utf-8")
        report_file = self.tmp / "reporte.md"
        report_file.write_text("# Informe", encoding="utf-8")
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                """
                INSERT INTO evidences (finding_id, file_path, evidence_type, sha256_hash)
                VALUES (?, ?, 'log', ?)
                """,
                (finding_id, str(ev_file), hashlib.sha256(ev_file.read_bytes()).hexdigest()),
            )
            conn.execute(
                """
                INSERT INTO report_versions (engagement_id, report_path, report_format, version, sha256)
                VALUES (?, ?, 'md', '1.0', ?)
                """,
                (
                    self.eng_id,
                    str(report_file),
                    hashlib.sha256(report_file.read_bytes()).hexdigest(),
                ),
            )

        report = verify_evidence.verify(str(self.db))
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["evidences"][0]["status"], "ok")
        self.assertEqual(report["report_versions"][0]["status"], "ok")
        self.assertTrue(any("ruta absoluta" in w for w in report["warnings"]))

        marked = verify_evidence.verify(str(self.db), mark_verified=True)
        self.assertTrue(marked["ok"])
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT verified FROM evidences").fetchone()[0], 1)

        ev_file.write_text("alterada", encoding="utf-8")
        report_file.unlink()
        report = verify_evidence.verify(str(self.db))
        self.assertFalse(report["ok"])
        self.assertEqual(report["evidences"][0]["status"], "mismatch")
        self.assertEqual(report["report_versions"][0]["status"], "missing")

    def test_verify_missing_and_unhashed_evidences(self):
        with sqlite3.connect(self.db) as conn:
            cur = conn.execute(
                """
                INSERT INTO findings (engagement_id, asset_id, finding_code, title, severity, description)
                VALUES (?, ?, 'FND-MISS', 'Hallazgo', 'Low', 'Descripción')
                """,
                (self.eng_id, self.asset_id),
            )
            finding_id = cur.lastrowid
            conn.execute(
                """
                INSERT INTO evidences (finding_id, file_path, evidence_type, sha256_hash)
                VALUES (?, ?, 'log', ?)
                """,
                (finding_id, str(self.tmp / "no-existe.txt"), "a" * 64),
            )
            no_hash = self.tmp / "sin_hash.txt"
            no_hash.write_text("dato", encoding="utf-8")
            conn.execute(
                """
                INSERT INTO evidences (finding_id, file_path, evidence_type, sha256_hash)
                VALUES (?, ?, 'log', NULL)
                """,
                (finding_id, str(no_hash)),
            )
        report = verify_evidence.verify(str(self.db))
        self.assertFalse(report["ok"])
        self.assertEqual({e["status"] for e in report["evidences"]}, {"missing", "no_hash"})
        self.assertTrue(any("archivo inexistente" in e for e in report["errors"]))
        self.assertTrue(any("sin sha256_hash" in e for e in report["errors"]))

    def test_verify_manifest_missing_and_invalid_json(self):
        invalid_manifest = self.tmp / "manifest_invalid.json"
        invalid_manifest.write_text("{no es json", encoding="utf-8")
        invalid_sha = hashlib.sha256(invalid_manifest.read_bytes()).hexdigest()
        with sqlite3.connect(self.db) as conn:
            for run_id, path, sha in (
                ("RUN-MISSING", str(self.tmp / "no_manifest.json"), "0" * 64),
                ("RUN-INVALID", str(invalid_manifest), invalid_sha),
            ):
                conn.execute(
                    """
                    INSERT INTO evidence_runs (
                        run_id, engagement_id, target, tool, command, exit_code,
                        started_at, manifest_path, manifest_sha256
                    ) VALUES (?, ?, ?, 'echo', 'echo', 0, '2026-01-01T00:00:00Z', ?, ?)
                    """,
                    (run_id, self.eng_id, TARGET, path, sha),
                )
        report = verify_evidence.verify(str(self.db))
        self.assertFalse(report["ok"])
        statuses = {r["run_id"]: r["status"] for r in report["evidence_runs"]}
        self.assertEqual(
            statuses,
            {"RUN-MISSING": "missing", "RUN-INVALID": "manifest_invalid"},
        )

    def test_verify_filters_by_engagement_and_detects_report_mismatch(self):
        with sqlite3.connect(self.db) as conn:
            cur = conn.execute("""
                INSERT INTO engagements (code, client_name, start_date)
                VALUES ('ENG-TEST-002', 'Otro cliente', '2026-01-01')
                """)
            other_eng = cur.lastrowid
            cur = conn.execute(
                "INSERT INTO assets (engagement_id, identifier, asset_type) VALUES (?, '10.0.0.20', 'ip')",
                (other_eng,),
            )
            other_asset = cur.lastrowid
            cur = conn.execute(
                """
                INSERT INTO findings (engagement_id, asset_id, finding_code, title, severity, description)
                VALUES (?, ?, 'FND-O', 'Otro hallazgo', 'Low', 'Descripción')
                """,
                (other_eng, other_asset),
            )
            other_finding = cur.lastrowid
            conn.execute(
                """
                INSERT INTO evidences (finding_id, file_path, evidence_type, sha256_hash)
                VALUES (?, ?, 'log', ?)
                """,
                (other_finding, str(self.tmp / "missing-other.txt"), "b" * 64),
            )

        report_file = self.tmp / "reporte.md"
        report_file.write_text("# Informe", encoding="utf-8")
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                """
                INSERT INTO report_versions (engagement_id, report_path, report_format, version, sha256)
                VALUES (?, ?, 'md', '1.0', ?)
                """,
                (
                    self.eng_id,
                    str(report_file),
                    hashlib.sha256(report_file.read_bytes()).hexdigest(),
                ),
            )

        report = verify_evidence.verify(str(self.db), engagement_code=CODE)
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["evidences"], [])
        self.assertEqual(len(report["report_versions"]), 1)

        report_file.write_text("# Alterado", encoding="utf-8")
        report = verify_evidence.verify(str(self.db), engagement_code=CODE)
        self.assertFalse(report["ok"])
        self.assertEqual(report["report_versions"][0]["status"], "mismatch")

    def test_verify_cli_json_exit_code_and_unknown_code(self):
        def run(argv: list[str]) -> tuple[int, str]:
            out = io.StringIO()
            exit_code = 0
            with (
                mock.patch.object(sys, "argv", ["verify_evidence.py", "--db", str(self.db), *argv]),
                redirect_stdout(out),
                redirect_stderr(io.StringIO()),
            ):
                try:
                    verify_evidence.main()
                except SystemExit as exc:
                    exit_code = exc.code if isinstance(exc.code, int) else 1
            return exit_code, out.getvalue()

        code, stdout = run(["--json"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(stdout)["ok"])

        code, stdout = run([])
        self.assertEqual(code, 0)
        self.assertIn("[OK] Integridad verificada sin errores.", stdout)

        with sqlite3.connect(self.db) as conn:
            cur = conn.execute(
                """
                INSERT INTO findings (engagement_id, asset_id, finding_code, title, severity, description)
                VALUES (?, ?, 'FND-FAIL', 'Fallo', 'Low', 'Descripción')
                """,
                (self.eng_id, self.asset_id),
            )
            conn.execute(
                """
                INSERT INTO evidences (finding_id, file_path, evidence_type, sha256_hash)
                VALUES (?, ?, 'log', ?)
                """,
                (cur.lastrowid, str(self.tmp / "falta.txt"), "c" * 64),
            )
        code, stdout = run(["--json"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(stdout)["ok"])

        code, stdout = run([])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL]", stdout)
        self.assertIn("[ERROR]", stdout)

        with (
            mock.patch.object(
                sys,
                "argv",
                ["verify_evidence.py", "--db", str(self.db), "--code", "ENG-NOPE"],
            ),
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaises(SystemExit) as ctx:
                verify_evidence.main()
        self.assertIn("No existe el engagement", str(ctx.exception))

    def test_verify_unknown_engagement_raises(self):
        with self.assertRaises(ValueError):
            verify_evidence.verify(str(self.db), engagement_code="ENG-NOPE")


if __name__ == "__main__":
    unittest.main()
