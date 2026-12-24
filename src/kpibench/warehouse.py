"""Run the dbt project against a throwaway DuckDB file, in-process.

Each run starts from a copy of a template database that holds only Elementary's empty tables, so no
metric or result can carry over from one faulted dataset to the next.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
from pathlib import Path

import duckdb
import pandas as pd

from . import config


class DbtError(RuntimeError):
    pass


def _close_duckdb() -> None:
    from dbt.adapters.duckdb.connections import DuckDBConnectionManager

    DuckDBConnectionManager.close_all_connections()


class Warehouse:
    def __init__(self, workdir: Path, template: Path | None = None):
        self.workdir = Path(workdir).resolve()
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.template = Path(template) if template else self.workdir / "template.duckdb"
        self.database = self.workdir / "run.duckdb"
        self._manifests: dict[str, object] = {}

    # ---- dbt ---------------------------------------------------------------------------------
    def _invoke(self, args: list[str], variables: dict | None = None,
                allow_test_failures: bool = False):
        from dbt.cli.main import dbtRunner

        os.environ["KPI_DUCKDB_PATH"] = self.database.as_posix()
        os.environ["DBT_TARGET_PATH"] = str(self.workdir / "target")
        os.environ["DBT_LOG_PATH"] = str(self.workdir / "logs")
        os.environ["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"
        common = ["--log-level", "none", "--project-dir", str(config.DBT_DIR),
                  "--profiles-dir", str(config.DBT_DIR)]
        # Test definitions depend on the training/detection variables, so parse once per set.
        parse_vars = {k: v for k, v in (variables or {}).items() if k != "custom_run_started_at"}
        key = json.dumps(parse_vars, sort_keys=True)
        if key not in self._manifests:
            parsed = dbtRunner().invoke(["parse", *common, "--vars", json.dumps(parse_vars)])
            if not parsed.success:
                raise DbtError(f"dbt parse failed: {parsed.exception}")
            self._manifests[key] = parsed.result
        extra = ["--vars", json.dumps(variables or {})]
        result = dbtRunner(manifest=self._manifests[key]).invoke([*args, *common, *extra])
        _close_duckdb()   # never let one run's in-memory database survive into the next
        if result.exception is not None:
            raise DbtError(f"dbt {args[0]} failed: {result.exception}")
        nodes = list(getattr(result.result, "results", []) or [])
        errors = [n for n in nodes if str(n.status) in ("error", "runtime error")]
        if errors:
            raise DbtError(f"dbt {args[0]}: " + "; ".join(
                f"{n.node.name}: {n.message}" for n in errors[:3]))
        if not result.success and not allow_test_failures:
            raise DbtError(f"dbt {args[0]} reported failure")
        return nodes

    def build_template(self) -> None:
        self.template.unlink(missing_ok=True)
        self.database.unlink(missing_ok=True)
        self._invoke(["run", "--select", "elementary"])
        with duckdb.connect(str(self.database)) as con:
            con.execute("checkpoint")
            found = con.execute("select count(*) from information_schema.tables "
                                "where table_name = 'data_monitoring_metrics'").fetchone()[0]
        if not found:
            raise DbtError("template database does not contain Elementary's tables")
        shutil.copy(self.database, self.template)

    def load(self, sales: pd.DataFrame, stores: pd.DataFrame) -> None:
        """Fresh database from the template, with these rows as the raw feed."""
        self.database.unlink(missing_ok=True)
        Path(str(self.database) + ".wal").unlink(missing_ok=True)
        shutil.copy(self.template, self.database)
        with duckdb.connect(str(self.database)) as con:
            con.execute("create schema if not exists raw")
            con.register("sales_frame", sales)
            con.register("stores_frame", stores)
            con.execute('create table raw.sales as select * replace (cast("Date" as date) as "Date") '
                        "from sales_frame")
            con.execute("create table raw.stores as select * from stores_frame")

    def build_models(self, variables: dict) -> None:
        self._invoke(["run", "--select", "package:kpibench"], variables)

    def test(self, tags: list[str], variables: dict):
        select = [f"tag:{t}" for t in tags]
        return self._invoke(["test", "--select", *select], variables, allow_test_failures=True)

    def query(self, sql: str) -> pd.DataFrame:
        with duckdb.connect(str(self.database)) as con:
            return con.execute(sql).df()


def run_variables(run_end: dt.date, train_weeks: int, det_days: int,
                  l1_calibrated_share: float) -> dict:
    """Variables for one run whose Elementary "now" is run_end at 00:00 (data is before it)."""
    return {
        "custom_run_started_at": f"{run_end.isoformat()} 00:00:00",
        "train_weeks": train_weeks,
        "train_days": train_weeks * 7,
        "det_days": det_days,
        "l1_min_share_default": config.L1_DEFAULT_MIN_SHARE,
        "l1_min_share_calibrated": l1_calibrated_share,
    }


logging.getLogger("elementary").setLevel(logging.ERROR)
