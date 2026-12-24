"""Tool compatibility check: does dbt-duckdb + Elementary + edr work on this machine?

Uses a tiny throwaway table generated in SQL (NOT the project dataset, and nothing here is a
benchmark result). It plants an obvious jump and checks that Elementary actually flags it, so a
test that silently sees no data cannot pass as "working".
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build" / "smoke"
LOG_DIR = ROOT / "logs"

PROJECT_YML = """\
name: smoke
version: "1.0"
profile: smoke
model-paths: ["models"]
flags:
  send_anonymous_usage_stats: false
  require_ref_searches_node_package_before_root: false
vars:
  disable_tracking: true
models:
  elementary:
    +schema: elementary
"""

FACT_SQL = """\
select d::date as sales_date,
       s as store_id,
       case when s % 2 = 0 then 'a' else 'b' end as store_type,
       100 + (s % 7) + (dayofyear(d) % 5)
         + case when d >= date '2014-03-01' and s % 2 = 0 then 100 else 0 end as sales
from range(date '2013-01-01', date '2014-03-11', interval 1 day) t(d), range(1, 21) u(s)
"""

SCHEMA_YML = """\
version: 2
models:
  - name: fact
    columns:
      - name: sales
        tests:
          - elementary.column_anomalies:
              arguments:
                timestamp_column: sales_date
                column_anomalies: [average]
                dimensions: [store_type]
"""


def tool(name: str) -> str:
    """Path to a console script inside the running interpreter's environment."""
    found = shutil.which(name, path=str(Path(sys.executable).parent))
    if not found:
        raise SystemExit(f"{name} not found next to {sys.executable}: run setup.ps1")
    return found


def run(args: list[str], log: list[str], env: dict[str, str]) -> int:
    proc = subprocess.run(args, cwd=WORK, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    log.append(f"$ {' '.join(args)}\n{proc.stdout}\n{proc.stderr}\n[exit {proc.returncode}]\n")
    print(f"  exit {proc.returncode}: {Path(args[0]).stem} {args[1]}")
    return proc.returncode


def write_project() -> None:
    (WORK / "models").mkdir(parents=True, exist_ok=True)
    database = (WORK / "smoke.duckdb").as_posix()
    profiles = (
        "smoke:\n  target: dev\n  outputs:\n"
        f"    dev: {{type: duckdb, path: '{database}', schema: main, threads: 1}}\n"
        "elementary:\n  target: default\n  outputs:\n"
        f"    default: {{type: duckdb, path: '{database}', schema: main_elementary, threads: 1}}\n"
    )
    files = {
        "dbt_project.yml": PROJECT_YML,
        "profiles.yml": profiles,
        "models/fact.sql": FACT_SQL,
        "models/schema.yml": SCHEMA_YML,
    }
    for name, text in files.items():
        (WORK / name).write_text(text, encoding="utf-8")
    shutil.copy(ROOT / "dbt" / "packages.yml", WORK / "packages.yml")
    (WORK / "smoke.duckdb").unlink(missing_ok=True)


def flagged_segments() -> list[str]:
    import duckdb

    with duckdb.connect(str(WORK / "smoke.duckdb"), read_only=True) as con:
        rows = con.execute("select result_row from main_elementary.test_result_rows").fetchall()
    scored = [json.loads(r[0]) for r in rows]
    return sorted({r["dimension_value"] for r in scored if r.get("is_anomalous")})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-deps", action="store_true", help="dbt_packages already present")
    parser.add_argument("--skip-edr", action="store_true")
    args = parser.parse_args()

    LOG_DIR.mkdir(exist_ok=True)
    write_project()
    env = dict(os.environ, DBT_PROFILES_DIR=str(WORK), PYTHONUTF8="1",
               DBT_SEND_ANONYMOUS_USAGE_STATS="false")
    log: list[str] = []
    checks: dict[str, bool] = {}
    dbt = tool("dbt")

    try:
        print("Smoke test (throwaway data, not a benchmark result)")
        if not args.skip_deps:
            checks["dbt_deps"] = run([dbt, "deps"], log, env) == 0
        checks["dbt_run"] = run([dbt, "run", "--no-partial-parse"], log, env) == 0
        # The test is expected to FAIL: that is Elementary detecting the planted jump.
        run([dbt, "test", "--vars", '{custom_run_started_at: "2014-03-02 12:00:00"}'], log, env)
        segments = flagged_segments()
        checks["elementary_flags_planted_jump"] = segments == ["a"]
        checks["no_adapter_internal_error"] = "DbtInternalError" not in "".join(log)
        if not args.skip_edr:
            report = WORK / "elementary_report.html"
            report.unlink(missing_ok=True)
            code = run([tool("edr"), "report", "--profiles-dir", str(WORK),
                        "--config-dir", str(ROOT / ".edr"), "--file-path", str(report),
                        "--open-browser", "false"], log, env)
            checks["edr_report"] = code == 0 and report.exists()
    except Exception as exc:  # record the failure so it can be read from the log
        log.append(f"smoke test crashed: {exc!r}\n")
        checks["completed"] = False

    packages = ["dbt-core", "dbt-duckdb", "duckdb", "elementary-data", "pandas", "numpy"]
    summary = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "versions": {p: version(p) for p in packages},
        "checks": checks,
        # The edr HTML report is not needed by the benchmark, so it warns instead of failing setup.
        "passed": bool(checks) and all(v for k, v in checks.items() if k != "edr_report"),
    }
    (LOG_DIR / "smoke_test.log").write_text("\n".join(log), encoding="utf-8")
    (LOG_DIR / "smoke_test.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if checks.get("edr_report") is False:
        print("WARNING: edr report did not work here; see logs/smoke_test.log")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
