#!/usr/bin/env python3
"""Registra una salida devuelta por el MCP de Kali como run de evidencia con manifiesto SHA-256."""
import hashlib, json, os, secrets, sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('/home/soporte/Escritorio/BruceOfficeV1.0')
DB = ROOT / 'db' / 'redteam.db'
sys.path.insert(0, str(ROOT / 'scripts'))
from bruce_lib import find_secret_hits  # noqa

def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def main():
    # args: tool target auth_code note stdout_file stderr_file rc
    tool, target, auth_code, note, out_f, err_f, rc = sys.argv[1:8]
    stdout = Path(out_f).read_bytes(); stderr = Path(err_f).read_bytes(); rc = int(rc)
    started = now()
    run_id = f"MCP-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
    run_dir = ROOT / 'evidence' / 'ENG-2026-003' / 'runs_mcp' / run_id
    run_dir.mkdir(parents=True, exist_ok=False); os.chmod(run_dir, 0o700)
    (run_dir / 'stdout.txt').write_bytes(stdout); (run_dir / 'stderr.txt').write_bytes(stderr)
    warnings = len(find_secret_hits(stdout.decode('utf-8','replace'))) + len(find_secret_hits(stderr.decode('utf-8','replace')))
    meta = {
        "run_id": run_id, "engagement": "ENG-2026-003", "auth_code": auth_code,
        "target": target, "tool": tool, "transport": "kali-linux MCP (SSH 192.168.68.105) -> /api/tools/nmap",
        "started_at": started, "finished_at": now(), "exit_code": rc, "note": note,
        "stdout_bytes": len(stdout), "stderr_bytes": len(stderr), "secret_pattern_warnings": warnings,
        "scope_manifest_version": 6,
    }
    (run_dir / 'meta.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    files = {}
    for n in ('stdout.txt', 'stderr.txt', 'meta.json'):
        b = (run_dir / n).read_bytes(); files[n] = {"sha256": sha(b), "size": len(b)}
    manifest = {"manifest_version": 1, "run_id": run_id, "meta": meta, "files": files}
    (run_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    msha = sha((run_dir / 'manifest.json').read_bytes())
    rel = (run_dir / 'manifest.json').relative_to(ROOT).as_posix()
    conn = sqlite3.connect(DB)
    auth_id = conn.execute("select id from authorizations where auth_code=?", (auth_code,)).fetchone()[0]
    conn.execute("""insert into evidence_runs (run_id, engagement_id, authorization_id, target, tool, command,
                    exit_code, started_at, finished_at, manifest_path, manifest_sha256)
                    values (?,4,?,?,?,?,?,?,?,?,?)""",
                 (run_id, auth_id, target, tool, f"MCP nmap_scan target={target} [{note}]", rc,
                  meta["started_at"], meta["finished_at"], rel, msha))
    conn.commit(); conn.close()
    print(json.dumps({"run_id": run_id, "manifest": rel, "manifest_sha256": msha, "warnings": warnings}))
if __name__ == '__main__':
    main()
