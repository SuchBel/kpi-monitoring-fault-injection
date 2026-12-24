"""Build Elementary's own HTML report (edr CLI) from one clean four-week window.

Written to build/ (not committed) because the report embeds local paths.
"""
from __future__ import annotations

import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kpibench import config, data  # noqa: E402
from kpibench.warehouse import Warehouse, run_variables  # noqa: E402

UPLOADS = {name: False for name in ("disable_tests_results", "disable_run_results",
                                    "disable_dbt_artifacts_autoupload",
                                    "disable_dbt_invocation_autoupload")}


def main() -> int:
    sales, stores = data.load_sales(), data.load_stores()
    end = dt.date(2014, 3, 11)
    rows = sales[(sales["Date"] < str(end)) &
                 (sales["Date"] >= str(end - dt.timedelta(days=config.TRAIN_DAYS)))]
    warehouse = Warehouse(config.BUILD_DIR / "edr")
    warehouse.build_template()
    warehouse.load(rows, stores)
    variables = {**run_variables(end, config.TRAIN_WEEKS, config.HORIZON_DAYS, 1.0), **UPLOADS}
    warehouse.build_models(variables)
    warehouse.test(["l1", "l2_configured"], variables)
    report = config.BUILD_DIR / "elementary_report.html"
    edr = shutil.which("edr", path=str(Path(sys.executable).parent))
    env = dict(os.environ, KPI_DUCKDB_PATH=warehouse.database.as_posix(), PYTHONUTF8="1")
    code = subprocess.run([edr, "report", "--profiles-dir", str(config.DBT_DIR), "--config-dir",
                           str(ROOT / ".edr"), "--file-path", str(report), "--open-browser",
                           "false"], env=env, cwd=config.BUILD_DIR).returncode
    print(f"edr report {'written to build/elementary_report.html' if code == 0 else 'FAILED'}")
    return code


if __name__ == "__main__":
    sys.exit(main())
