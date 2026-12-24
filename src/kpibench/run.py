"""Run the benchmark: python -m kpibench.run --seeds 10 --workers 4

Every unit of work writes its own file under build/runs/<fingerprint>/, so an interrupted run
resumes where it stopped. The fingerprint covers the code, the dbt project and the data.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import logging
import multiprocessing
import os
import platform
import shutil
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib.metadata import version
from pathlib import Path

import pandas as pd

from . import calibrate, config, data, decoys, faults, metrics
from .monitors import l2_elementary
from .monitors.l3_context import ContextMonitor
from .replay import day_level, warehouse_pass
from .warehouse import Warehouse

CALIBRATION_WEEKS = 53                                    # all of 2013, plus 6 unused days
CALIBRATION_RUN_END = config.DATA_START + dt.timedelta(days=CALIBRATION_WEEKS * 7)
_STATE: dict = {}


# ---- preparation -------------------------------------------------------------------------------
def fingerprint() -> str:
    digest = hashlib.sha256()
    # report.py only reads results/, so editing it must not discard finished benchmark runs
    files = sorted(p for p in (config.ROOT / "src").rglob("*.py")
                   if p.name != "report.py") + sorted(
        p for p in config.DBT_DIR.rglob("*") if p.suffix in (".sql", ".yml")
        and not {"dbt_packages", "target", "logs"} & set(p.parts))
    for path in [*files, config.RAW_DIR / "train.csv", config.RAW_DIR / "store.csv"]:
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:12]


def fit_context_monitor(sales: pd.DataFrame, stores: pd.DataFrame):
    calibration = sales[sales["Date"] <= pd.Timestamp(config.CALIBRATION_END)]
    monitor = ContextMonitor(stores)
    return monitor, monitor.fit(calibration)


def calibration_row_share(sales: pd.DataFrame, stores: pd.DataFrame) -> pd.Series:
    calibration = sales[sales["Date"] <= pd.Timestamp(config.CALIBRATION_END)]
    return calibration.groupby("Date").size() / len(stores)


def build_jobs(seeds: int) -> list[dict]:
    jobs = [{"id": "calibration", "kind": "calibration"}]
    end = config.EVAL_START + dt.timedelta(days=config.HORIZON_DAYS - 1)
    while end - dt.timedelta(days=config.HORIZON_DAYS) <= config.EVAL_END:
        jobs.append({"id": f"grid_{end:%Y%m%d}", "kind": "grid", "end": end})
        end += dt.timedelta(days=config.HORIZON_DAYS)
    starts = sorted({faults.seed_plan(s)["start"] for s in range(seeds)})
    jobs += [{"id": f"clean_{d:%Y%m%d}", "kind": "clean", "start": d} for d in starts]
    # Seed-major order: after k seeds every scenario has k runs.
    for seed in range(seeds):
        for scenario, magnitudes in faults.SCENARIOS.items():
            for index, magnitude in enumerate(magnitudes):
                jobs.append({"id": f"fault_{scenario}_{faults.magnitude_label(scenario, magnitude)}"
                                   f"_s{seed:03d}",
                             "kind": "fault", "scenario": scenario, "index": index, "seed": seed})
    return jobs


# ---- workers -----------------------------------------------------------------------------------
def _init_worker(out_dir: str, template: str, l1_share: float) -> None:
    logging.disable(logging.CRITICAL)
    sales, stores = data.load_sales(), data.load_stores()
    monitor, _ = fit_context_monitor(sales, stores)
    workdir = config.BUILD_DIR / "work" / f"w{os.getpid()}"
    _STATE.update(sales=sales, stores=stores, monitor=monitor, l1_share=l1_share,
                  ticket=faults.calibration_ticket(sales), out=Path(out_dir),
                  warehouse=Warehouse(workdir, template=Path(template)))


def _window(start: dt.date) -> tuple[dt.date, list[dt.date]]:
    end = start + dt.timedelta(days=config.HORIZON_DAYS)
    return end, config.date_range(start, end - dt.timedelta(days=1))


def _run_job(job: dict) -> str:
    sales, stores, warehouse = _STATE["sales"], _STATE["stores"], _STATE["warehouse"]
    monitor, share, out = _STATE["monitor"], _STATE["l1_share"], _STATE["out"]
    if job["kind"] == "calibration":
        _, anomaly = warehouse_pass(warehouse, sales, stores, CALIBRATION_RUN_END, share,
                                    train_weeks=CALIBRATION_WEEKS)
        scores = l2_elementary.calibration_scores(anomaly, pd.Timestamp(config.CALIBRATION_END))
        result = pd.concat([pd.DataFrame({"layer": "L2_elementary", "setting": setting,
                                          "date": s.index, "score": s.to_numpy()})
                            for setting, s in scores.items()], ignore_index=True)
    elif job["kind"] == "grid":
        days = [d for d in config.date_range(job["end"] - dt.timedelta(days=config.HORIZON_DAYS),
                                             job["end"] - dt.timedelta(days=1))
                if config.EVAL_START <= d <= config.EVAL_END]
        result = day_level(warehouse, monitor, sales, stores, job["end"], days, share)
    elif job["kind"] == "clean":
        end, days = _window(job["start"])
        result = day_level(warehouse, monitor, sales, stores, end, days, share)
        result["start_date"] = job["start"]
    else:
        magnitude = faults.SCENARIOS[job["scenario"]][job["index"]]
        faulted, label = faults.inject(sales, stores, job["scenario"], magnitude, job["seed"],
                                       _STATE["ticket"])
        end, days = _window(label.start_date)
        result = day_level(warehouse, monitor, faulted, stores, end, days, share)
        for key, value in label.as_dict().items():
            result[key] = value
    result["job"] = job["id"]
    tmp = out / f"{job['id']}.tmp"
    result.to_csv(tmp, index=False)
    tmp.replace(out / f"{job['id']}.csv")
    return job["id"]


def execute(jobs: list[dict], workers: int, out: Path, l1_share: float) -> list[str]:
    template_dir = config.BUILD_DIR / "template"
    Warehouse(template_dir).build_template()
    pending = [j for j in jobs if not (out / f"{j['id']}.csv").exists()]
    print(f"{len(jobs)} jobs, {len(jobs) - len(pending)} already done, {workers} workers",
          flush=True)
    failures, started = [], time.time()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context, initializer=_init_worker,
                             initargs=(str(out), str(template_dir / "template.duckdb"),
                                       l1_share)) as pool:
        futures = {pool.submit(_run_job, job): job["id"] for job in pending}
        for count, future in enumerate(as_completed(futures), 1):
            try:
                future.result()
            except Exception:
                failures.append(f"{futures[future]}\n{traceback.format_exc()}")
                print(f"FAILED {futures[future]}", flush=True)
            elapsed = time.time() - started
            if count % 5 == 0 or count == len(pending):
                left = elapsed / count * (len(pending) - count)
                print(f"  {count}/{len(pending)} done, {elapsed / 60:.0f} min elapsed, "
                      f"about {left / 60:.0f} min left", flush=True)
    return failures


# ---- aggregation -------------------------------------------------------------------------------
def _read(out: Path, jobs: list[dict], kind: str) -> pd.DataFrame:
    frames = [pd.read_csv(out / f"{j['id']}.csv", parse_dates=["date"],
                          dtype={"magnitude": str}) for j in jobs if j["kind"] == kind]
    return pd.concat(frames, ignore_index=True)


def aggregate(jobs: list[dict], out: Path, seeds: int, sales: pd.DataFrame,
              stores: pd.DataFrame, results: Path = config.RESULTS_DIR) -> None:
    results.mkdir(exist_ok=True)
    _, l3_calibration = fit_context_monitor(sales, stores)
    l2_calibration = _read(out, jobs, "calibration")
    share = calibration_row_share(sales, stores)

    thresholds, table = {}, []
    calibration_series = {("L3_context", "calibrated"): l3_calibration}
    for setting in config.SETTINGS:
        part = l2_calibration[l2_calibration["setting"] == setting]
        calibration_series[("L2_elementary", setting)] = part.set_index("date")["score"]
    thresholds[("L2_elementary", "default", None)] = config.ELEMENTARY_DEFAULT_SENSITIVITY
    thresholds[("L3_context", "default", None)] = config.L3_DEFAULT_Z
    for layer in ("L2_elementary", "L3_context"):
        scores = calibration_series[(layer, "calibrated")]
        for budget in config.FA_BUDGETS:
            value = calibrate.threshold_for_budget(scores, budget)
            thresholds[(layer, "calibrated", budget)] = value
            table.append((layer, "calibrated", budget, value, float((scores > value).mean())))
    for budget in config.FA_BUDGETS:
        value = calibrate.row_share_threshold(share, budget)
        table.append(("L1_dbt_tests", "calibrated", budget, value, float((share < value).mean())))
    for layer, value in (("L2_elementary", config.ELEMENTARY_DEFAULT_SENSITIVITY),
                         ("L3_context", config.L3_DEFAULT_Z)):
        series = calibration_series.get((layer, "default"), calibration_series[(layer, "calibrated")])
        table.append((layer, "default", None, value, float((series > value).mean())))
    table.append(("L1_dbt_tests", "default", None, config.L1_DEFAULT_MIN_SHARE,
                  float((share < config.L1_DEFAULT_MIN_SHARE).mean())))
    pd.DataFrame(table, columns=["layer", "setting", "budget", "threshold",
                                 "calibration_alarm_rate"]).to_csv(results / "thresholds.csv",
                                                                   index=False)

    clean = _read(out, jobs, "clean")
    fault = _read(out, jobs, "fault")
    grid = _read(out, jobs, "grid")
    primary = config.PRIMARY_BUDGET

    records = []
    for budget in config.FA_BUDGETS:
        clean_alarm = clean.assign(alarm=metrics.alarms(clean, thresholds, budget))
        fault_alarm = fault.assign(alarm=metrics.alarms(fault, thresholds, budget))
        clean_days = {key: set(part.loc[part["alarm"], "date"]) for key, part in
                      clean_alarm.groupby(["start_date", "layer", "setting"])}
        keys = ["scenario", "magnitude", "seed", "layer", "setting"]
        for key, part in fault_alarm.groupby(keys, sort=True):
            row = dict(zip(keys, key))
            first = part.iloc[0]
            start = pd.Timestamp(first["start_date"])
            found = metrics.detect(set(part.loc[part["alarm"], "date"]),
                                   clean_days[(first["start_date"], row["layer"],
                                               row["setting"])], start)
            reason = ""
            if found["detected"]:
                day = start + pd.Timedelta(days=int(found["ttd_days"]))
                reason = part.loc[part["date"] == day, "reason"].iloc[0]
            records.append({**row, "budget": budget, "start_date": first["start_date"],
                            "segment": first["segment"], **found, "first_reason": reason})
    detections = pd.DataFrame(records)
    detections.to_csv(results / "detections.csv", index=False)
    at_primary = detections[detections["budget"] == primary]
    metrics.summarise_detections(at_primary, ["scenario", "magnitude", "layer", "setting"]) \
        .to_csv(results / "summary_by_magnitude.csv", index=False)
    metrics.summarise_detections(at_primary, ["scenario", "layer", "setting"]) \
        .to_csv(results / "summary_by_scenario.csv", index=False)
    metrics.summarise_detections(detections, ["budget", "layer", "setting"]) \
        .to_csv(results / "summary_by_budget.csv", index=False)
    matrix = metrics.summarise_detections(at_primary[at_primary["setting"] == "calibrated"],
                                          ["scenario", "layer"])
    matrix.pivot(index="scenario", columns="layer", values="detection_rate") \
        .to_csv(results / "who_catches_what.csv")

    decoy = decoys.decoy_table(sales)
    decoy.to_csv(results / "decoy_days.csv")
    grid["alarm"] = metrics.alarms(grid, thresholds, primary)
    metrics.false_alarm_rates(grid, decoy, decoys.DECOY_TYPES) \
        .to_csv(results / "false_alarms.csv", index=False)

    ticket = faults.calibration_ticket(sales)
    labels = fault.drop_duplicates("job")[["scenario", "magnitude", "seed", "start_date",
                                           "end_date", "segment", "n_stores", "n_rows_changed"]]
    labels.sort_values(["scenario", "magnitude", "seed"]).to_csv(results / "ground_truth.csv",
                                                                 index=False)
    daily = pd.concat([grid.drop(columns=["alarm"]).assign(kind="grid"),
                       clean.assign(kind="clean"), fault.assign(kind="fault")], ignore_index=True)
    daily[["job", "kind", "layer", "setting", "date", "score", "reason"]] \
        .to_csv(results / "daily_scores.csv", index=False, float_format="%.5g")

    packages = ["dbt-core", "dbt-duckdb", "duckdb", "elementary-data", "pandas", "numpy"]
    info = {"seeds": seeds, "horizon_days": config.HORIZON_DAYS, "primary_budget": primary,
            "fault_runs": int(fault["job"].nunique()), "python": platform.python_version(),
            "platform": platform.platform(), "versions": {p: version(p) for p in packages},
            "fingerprint": out.name, "revenue_per_customer_2013": round(ticket, 4),
            "finished": dt.datetime.now().isoformat(timespec="seconds")}
    (results / "run_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--workers", type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--fresh", action="store_true", help="discard cached runs")
    args = parser.parse_args()

    sales, stores = data.load_sales(), data.load_stores()
    if not (config.DBT_DIR / "dbt_packages" / "elementary").exists():
        print("dbt packages are missing: run setup.ps1 (or dbt deps) first")
        return 1
    if args.fresh:
        shutil.rmtree(config.BUILD_DIR, ignore_errors=True)
    out = config.BUILD_DIR / "runs" / fingerprint()
    out.mkdir(parents=True, exist_ok=True)
    l1_share = calibrate.row_share_threshold(calibration_row_share(sales, stores),
                                             config.PRIMARY_BUDGET)
    jobs = build_jobs(args.seeds)
    failures = execute(jobs, args.workers, out, l1_share)
    if failures:
        log = config.ROOT / "logs" / "failed_jobs.log"
        log.parent.mkdir(exist_ok=True)
        log.write_text("\n\n".join(failures), encoding="utf-8")
        print(f"{len(failures)} jobs failed; see {log}. No results written.")
        return 1
    aggregate(jobs, out, args.seeds, sales, stores)
    print(f"Results written to {config.RESULTS_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
