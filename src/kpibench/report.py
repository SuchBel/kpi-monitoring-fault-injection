"""Charts, results/report.html, incident write-ups and the measured block of README.md.

Everything numeric here is read from results/*.csv; nothing is typed by hand.
Run alone with: python -m kpibench.report
"""
from __future__ import annotations

import base64
import html
import json
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from . import config  # noqa: E402

NAMES = {"L1_dbt_tests": "L1 dbt tests", "L2_elementary": "L2 Elementary",
         "L3_context": "L3 context monitor"}
COLOURS = {"L1_dbt_tests": "#257de0", "L2_elementary": "#f47230", "L3_context": "#00b894"}
MARKERS = {"L1_dbt_tests": "o", "L2_elementary": "s", "L3_context": "^"}
SCENARIO_NAMES = {"A_segment_inflation": "A. Segment inflation",
                  "B_definition_change": "B. Definition change",
                  "C_duplicate_window": "C. Duplicate window",
                  "D_silent_drop": "D. Silent store drop",
                  "E_stale_segment": "E. Stale segment"}
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
LAYERS = list(config.LAYERS)


def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _legend(fig):
    handles = [plt.Line2D([], [], color=COLOURS[l], marker=MARKERS[l], linewidth=2, label=NAMES[l])
               for l in LAYERS]
    fig.legend(handles=handles, loc="upper center", ncol=3, frameon=False, fontsize=9,
               bbox_to_anchor=(0.5, 0.955))


def _save(fig, name):
    fig.savefig(config.RESULTS_DIR / name, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def chart_detection(by_magnitude: pd.DataFrame, setting: str, name: str):
    data = by_magnitude[by_magnitude["setting"] == setting]
    panels = [("A_segment_inflation", None, "A. Segment inflation"),
              ("B_definition_change", None, "B. Definition change"),
              ("D_silent_drop", None, "D. Silent store drop")]
    panels += [("C_duplicate_window", w, f"C. Duplicates, {w}-day window") for w in (7, 14, 30)]
    fig, axes = plt.subplots(2, 3, figsize=(11, 6.4), sharey=True)
    for ax, (scenario, window, title) in zip(axes.flat, panels):
        part = data[data["scenario"] == scenario]
        if window:
            part = part[part["magnitude"].str.startswith(f"{window}d_")]
        size = part["magnitude"].str.extract(r"(\d+)pct")[0].astype(int)
        order = sorted(size.unique())
        for offset, layer in zip((-0.08, 0.0, 0.08), LAYERS):
            mine = part[part["layer"] == layer].assign(size=size).sort_values("size")
            x = np.array([order.index(v) for v in mine["size"]]) + offset
            y = mine["detection_rate"].to_numpy()
            error = np.clip([y - mine["ci_low"], mine["ci_high"] - y], 0, None)
            ax.errorbar(x, y, yerr=error, color=COLOURS[layer], marker=MARKERS[layer],
                        linewidth=2, markersize=6, elinewidth=1, capsize=2)
        ax.set_xticks(range(len(order)), [f"{v}%" for v in order])
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.set_ylim(-0.04, 1.04)
        ax.set_xlabel("share of stores" if scenario[0] in "CD" else "size of change",
                      fontsize=8.5, color=MUTED)
        _style(ax)
    axes[0, 0].set_ylabel("detection rate", fontsize=9, color=MUTED)
    axes[1, 0].set_ylabel("detection rate", fontsize=9, color=MUTED)
    fig.suptitle(f"Detection rate within {config.HORIZON_DAYS} days ({setting} settings, "
                 "95% Wilson intervals)", fontsize=11, color=INK, y=0.995)
    _legend(fig)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    _save(fig, name)


def _grouped(ax, table: pd.DataFrame, labels: list[str], fmt: str):
    """table: index = group, columns = layers."""
    width = 0.26
    for i, layer in enumerate(LAYERS):
        values = table[layer].to_numpy(dtype=float)
        x = np.arange(len(table)) + (i - 1) * width
        ax.bar(x, np.nan_to_num(values), width - 0.03, color=COLOURS[layer])
        for xi, value in zip(x, values):
            text = "none" if np.isnan(value) else fmt.format(value)
            ax.annotate(text, (xi, 0 if np.isnan(value) else value), xytext=(0, 2),
                        textcoords="offset points", ha="center", va="bottom", fontsize=7.5,
                        color=MUTED)
    ax.set_xticks(range(len(table)), labels)
    _style(ax)


def chart_ttd(by_magnitude: pd.DataFrame):
    """Only cases where some layer's median is above 0 days; the rest are same-day."""
    data = by_magnitude[by_magnitude["setting"] == "calibrated"]
    slow = data[data["ttd_median"] > 0][["scenario", "magnitude"]].drop_duplicates()
    cases = sorted(map(tuple, slow.to_numpy()), key=lambda c: (c[0], magnitude_key(c[1])))
    if not cases:
        cases = [("E_stale_segment", "freeze")]
    indexed = data.set_index(["scenario", "magnitude", "layer"])
    fig, ax = plt.subplots(figsize=(11, 4.2))
    width, top = 0.26, 1.0
    for i, layer in enumerate(LAYERS):
        for position, (scenario, magnitude) in enumerate(cases):
            row = indexed.loc[(scenario, magnitude, layer)]
            x = position + (i - 1) * width
            median = 0.0 if pd.isna(row["ttd_median"]) else float(row["ttd_median"])
            top = max(top, median)
            ax.bar(x, median, width - 0.03, color=COLOURS[layer])
            days = "none" if pd.isna(row["ttd_median"]) else f"{median:g} d"
            ax.annotate(f"{days}\n{int(row['detected'])}/{int(row['n'])}", (x, median),
                        xytext=(0, 2), textcoords="offset points", ha="center", va="bottom",
                        fontsize=7.5, color=MUTED)
    labels = [f"{s[0]}. {m.replace('pct', '%')}" for s, m in cases]
    ax.set_xticks(range(len(cases)), labels)
    ax.set_ylim(0, top * 1.22)
    ax.set_ylabel("median days after fault start", fontsize=9, color=MUTED)
    _style(ax)
    fig.suptitle("Time to detect where a median is above 0 days (labels: median, runs detected)",
                 fontsize=11, color=INK, y=1.02)
    _legend(fig)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    _save(fig, "time_to_detect.png")


def chart_false_alarms(false_alarms: pd.DataFrame):
    groups = ["clean", "decoy", "known_gap"]
    labels = ["clean days", "decoy days", "known data gap"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True)
    for ax, setting in zip(axes, config.SETTINGS):
        data = false_alarms[false_alarms["setting"] == setting]
        table = data.pivot(index="day_group", columns="layer",
                           values="false_alarm_rate").loc[groups, LAYERS]
        _grouped(ax, table, labels, "{:.0%}")
        ax.set_title(f"{setting} settings", fontsize=10, color=INK, loc="left")
        ax.set_ylim(0, 1.08)
    axes[0].set_ylabel("share of days with an alarm", fontsize=9, color=MUTED)
    fig.suptitle("Alarms on evaluation days with no injected fault", fontsize=11, color=INK, y=1.02)
    _legend(fig)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    _save(fig, "false_alarms.png")


def chart_matrix(matrix: pd.DataFrame):
    table = matrix.set_index("scenario")[LAYERS]
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    cmap = LinearSegmentedColormap.from_list("blue", ["#f5f8fd", "#257de0"])
    ax.imshow(table.to_numpy(), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(3), [NAMES[l] for l in LAYERS])
    ax.set_yticks(range(len(table)), [SCENARIO_NAMES[s] for s in table.index])
    ax.tick_params(length=0, labelsize=9, colors=INK)
    for (row, col), value in np.ndenumerate(table.to_numpy()):
        ax.text(col, row, f"{value:.0%}", ha="center", va="center", fontsize=10,
                color="white" if value > 0.6 else INK)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title("Who catches what (calibrated, all magnitudes pooled)", fontsize=11, color=INK)
    fig.tight_layout()
    _save(fig, "who_catches_what.png")


# ---- text ----------------------------------------------------------------------------------------
def md_table(frame: pd.DataFrame) -> str:
    head = "| " + " | ".join(frame.columns) + " |"
    rule = "|" + "|".join("---" for _ in frame.columns) + "|"
    body = ["| " + " | ".join(str(v) for v in row) + " |" for row in frame.to_numpy()]
    return "\n".join([head, rule, *body])


def pct(value: float) -> str:
    return "n/a" if pd.isna(value) else f"{value:.0%}" if value in (0, 1) or value >= 0.1 \
        else f"{value:.1%}"


def detection_cell(row) -> str:
    return (f"{pct(row['detection_rate'])} ({int(row['detected'])}/{int(row['n'])}, "
            f"CI {pct(row['ci_low'])} to {pct(row['ci_high'])})")


def ttd_cell(row) -> str:
    if row["detected"] == 0:
        return f"never (missed {int(row['missed'])})"
    return (f"{row['ttd_median']:g} d (IQR {row['ttd_q25']:g} to {row['ttd_q75']:g}), "
            f"missed {int(row['missed'])}")


def wide(frame: pd.DataFrame, index: list[str], cell) -> pd.DataFrame:
    frame = frame.assign(cell=frame.apply(cell, axis=1))
    table = frame.pivot_table(index=index, columns="layer", values="cell", aggfunc="first",
                              sort=False)[LAYERS]
    return table.rename(columns=NAMES).reset_index()


def load() -> dict:
    r = config.RESULTS_DIR
    out = {name: pd.read_csv(r / f"{name}.csv", dtype={"magnitude": str}) for name in
           ("detections", "summary_by_magnitude", "summary_by_scenario", "summary_by_budget",
            "who_catches_what", "false_alarms", "thresholds", "ground_truth")}
    out["info"] = json.loads((r / "run_info.json").read_text(encoding="utf-8"))
    out["summary_by_magnitude"] = out["summary_by_magnitude"].sort_values(
        "magnitude", key=lambda s: s.map(magnitude_key), kind="stable").sort_values(
        "scenario", kind="stable")
    return out


def magnitude_key(magnitude: str) -> tuple[int, ...]:
    """'10pct' -> (10,), '14d_30pct' -> (14, 30), so 5% sorts before 10%."""
    return tuple(int(n) for n in re.findall(r"\d+", str(magnitude)))


def primary_detections(res: dict) -> pd.DataFrame:
    d = res["detections"]
    return d[(d["budget"] == res["info"]["primary_budget"]) & (d["setting"] == "calibrated")]


def small_fault_line(res: dict) -> str:
    d = primary_detections(res)
    d = d[d["scenario"].isin(["A_segment_inflation", "B_definition_change"])
          & d["magnitude"].isin(["5pct", "10pct"])]
    parts = []
    for layer in LAYERS:
        mine = d[d["layer"] == layer]
        found = mine[mine["detected"]]
        text = f"{NAMES[layer]} {len(found)} of {len(mine)}"
        if len(found):
            text += f" (median {found['ttd_days'].median():g} days)"
        parts.append(text)
    return "The smallest segment faults (A and B at 5% and 10%) were caught: " + ", ".join(parts) + "."


def headline(res: dict) -> list[str]:
    primary = res["info"]["primary_budget"]
    pooled = res["summary_by_budget"]
    pooled = pooled[(pooled["budget"] == primary) & (pooled["setting"] == "calibrated")]
    pooled = pooled.set_index("layer")
    fa = res["false_alarms"]
    fa = fa[fa["setting"] == "calibrated"].set_index(["layer", "day_group"])["false_alarm_rate"]
    by_scenario = res["summary_by_scenario"]
    by_scenario = by_scenario[by_scenario["setting"] == "calibrated"]
    mean_rate = by_scenario.groupby("layer")["detection_rate"].mean()
    lines = [
        "1. **Detection within {} days**, calibrated, average of the five scenarios (each counted "
        "equally): ".format(config.HORIZON_DAYS)
        + ", ".join(f"{NAMES[l]} {pct(mean_rate[l])}" for l in LAYERS) + ".",
        "2. **False alarms on clean evaluation days**: "
        + ", ".join(f"{NAMES[l]} {pct(fa[(l, 'clean')])}" for l in LAYERS)
        + " (on decoy days: " + ", ".join(pct(fa[(l, "decoy")]) for l in LAYERS) + ").",
        "3. **Median days to detect** (all detected fault runs pooled): "
        + ", ".join(f"{NAMES[l]} "
                    + ("none detected" if pooled.loc[l, "detected"] == 0 else
                       f"{pooled.loc[l, 'ttd_median']:g} (missed {int(pooled.loc[l, 'missed'])})")
                    for l in LAYERS) + ". " + small_fault_line(res),
    ]
    return lines


def tables(res: dict) -> dict[str, pd.DataFrame]:
    by_scenario = res["summary_by_scenario"].copy()
    by_scenario["scenario"] = by_scenario["scenario"].map(SCENARIO_NAMES)
    by_magnitude = res["summary_by_magnitude"].copy()
    by_magnitude["scenario"] = by_magnitude["scenario"].map(SCENARIO_NAMES)
    calibrated = by_scenario[by_scenario["setting"] == "calibrated"]
    default = by_scenario[by_scenario["setting"] == "default"]
    fa = res["false_alarms"].copy()
    fa["cell"] = fa.apply(lambda r: f"{pct(r['false_alarm_rate'])} "
                                    f"({int(r['alarm_days'])}/{int(r['days'])})", axis=1)
    fa_wide = fa.pivot_table(index=["setting", "day_group"], columns="layer", values="cell",
                             aggfunc="first", sort=False)[LAYERS].rename(columns=NAMES).reset_index()
    budget = res["summary_by_budget"]
    budget = budget[budget["setting"] == "calibrated"].copy()
    budget["budget"] = budget["budget"].map(lambda b: f"{b:.0%}")
    return {
        "Detection by scenario, calibrated": wide(calibrated, ["scenario"], detection_cell),
        "Time to detect by scenario, calibrated": wide(calibrated, ["scenario"], ttd_cell),
        "Detection by scenario, default settings": wide(default, ["scenario"], detection_cell),
        "False alarms (no fault injected)": fa_wide,
        "Detection at other false-alarm budgets": wide(budget, ["budget"], detection_cell),
        "Detection by magnitude, calibrated": wide(
            by_magnitude[by_magnitude["setting"] == "calibrated"], ["scenario", "magnitude"],
            detection_cell),
        "Thresholds": res["thresholds"].round(4).fillna("-"),
    }


def verdicts(res: dict) -> list[str]:
    """Plain statements of where the custom monitor helps and where it does not."""
    data = res["summary_by_scenario"]
    data = data[data["setting"] == "calibrated"].set_index(["scenario", "layer"])
    detections = primary_detections(res)
    lines = []
    for scenario in sorted(data.index.get_level_values(0).unique()):
        rows = data.loc[scenario]
        other = rows.loc[["L1_dbt_tests", "L2_elementary"], "detection_rate"].idxmax()
        mine, theirs = rows.loc["L3_context"], rows.loc[other]
        a, b = mine["detection_rate"], theirs["detection_rate"]
        if a > b + 0.05:
            text = f"L3 detects more ({pct(a)}) than the best off-the-shelf layer " \
                   f"({NAMES[other]}, {pct(b)})."
        elif b > a + 0.05:
            text = f"{NAMES[other]} beats L3 ({pct(b)} against {pct(a)})."
        else:
            text = f"L3 adds little: {pct(a)} against {pct(b)} for {NAMES[other]}."
        if abs(a - b) > 0.05 and mine["ci_low"] <= theirs["ci_high"] \
                and theirs["ci_low"] <= mine["ci_high"]:
            text += " Their 95% intervals overlap."
        # same faults and seeds for every layer, so the runs can be compared one by one
        part = detections[detections["scenario"] == scenario]
        caught = part.pivot(index=["magnitude", "seed"], columns="layer", values="detected")
        x, y = caught["L3_context"].astype(bool), caught[other].astype(bool)
        text += (f" Of {len(caught)} runs, only L3 caught {int((x & ~y).sum())} and only "
                 f"{NAMES[other]} caught {int((y & ~x).sum())}.")
        lines.append(f"- **{SCENARIO_NAMES[scenario]}**: {text}")

    ab = detections[detections["scenario"].isin(["A_segment_inflation", "B_definition_change"])
                    & detections["detected"]]
    counts = []
    for layer, marker in (("L2_elementary", "sales_per_customer"), ("L3_context", "ticket")):
        reasons = ab.loc[ab["layer"] == layer, "first_reason"].fillna("")
        counts.append(f"{int(reasons.str.contains(marker).sum())} of {len(reasons)} "
                      f"{NAMES[layer]} detections")
    lines += ["", "In A and B, the strongest signal on the first alarm day was **sales per "
              "customer** in " + " and ".join(counts) + ". The injected faults change `Sales` but "
              "not `Customers`, so this ratio moves. A fault that moved both together would not "
              "show up in it."]
    return lines


def write_html(res: dict):
    def image(name):
        raw = base64.b64encode((config.RESULTS_DIR / name).read_bytes()).decode()
        return f'<img alt="{name}" src="data:image/png;base64,{raw}">'

    info = res["info"]
    body = ["<h1>KPI monitoring fault-injection benchmark</h1>",
            "<p>A simulation on the public Rossmann Store Sales data. It does not reproduce any "
            "real company's incident.</p>",
            f"<p>{info['seeds']} seeds per scenario and magnitude, {info['fault_runs']} fault runs. "
            f"Finished {info['finished']} on {html.escape(info['platform'])}.</p>",
            "<ol>" + "".join(f"<li>{_inline(line[3:])}</li>" for line in headline(res)) + "</ol>"]
    body += [image(n) for n in ("who_catches_what.png", "detection_calibrated.png",
                                "detection_default.png", "time_to_detect.png",
                                "false_alarms.png")]
    for title, frame in tables(res).items():
        body.append(f"<h2>{title}</h2>" + frame.to_html(index=False, border=0))
    style = ("body{font:15px/1.5 system-ui,sans-serif;color:#191919;max-width:1100px;margin:32px "
             "auto;padding:0 16px}img{max-width:100%;margin:18px 0}table{border-collapse:collapse;"
             "font-size:13px}td,th{border-bottom:1px solid #e6e6e6;padding:5px 10px;"
             "text-align:left}h2{margin-top:32px;font-size:18px}")
    page = ("<!doctype html><html lang='en'><meta charset='utf-8'><title>KPI monitoring benchmark"
            f"</title><style>{style}</style><body>{''.join(body)}</body></html>")
    (config.RESULTS_DIR / "report.html").write_text(page, encoding="utf-8")


def _inline(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text))


INCIDENTS = [
    ("A_segment_inflation", "segment_inflation.md", "Segment inflation",
     "NinjaCat, 13 November 2025: a performance optimisation changed how data was filtered by "
     "advertiser and dashboards showed inflated numbers. NinjaCat's report says customers "
     "reported it first. "
     "<https://docs.ninjacat.io/docs/incident-report-nov-13-2025>",
     "From the start date, `Sales` for one StoreType or Assortment segment is multiplied by 1 + m.",
     ["A comparison of each segment with the rest of the chain at a finer grain (region, format).",
      "A pre-deploy check that re-computes yesterday's KPIs with old and new query logic."]),
    ("B_definition_change", "definition_change.md", "Silent definition change",
     "Appfigures, May 2025: Google changed what its download metric counted (re-downloads counted "
     "as first-time downloads). <https://status.appfigures.com/incidents/r9z9cy7n32bb>",
     "From the start date, one segment's `Sales` also includes m times customers times the 2013 "
     "average revenue per customer. No schema or null change. This analog is close to scenario A "
     "in effect, which limits what it can tell apart.",
     ["A data contract with the upstream owner that names the metric definition and its version.",
      "Reconciliation against a second, independently produced source (finance, the till system)."]),
    ("C_duplicate_window", "duplicate_window.md", "Duplicated data over a window",
     "Chartbeat, July to August 2025: pageview counts were inflated over a date window, later "
     "deduplicated and backfilled. <https://status.chartbeat.com/incidents/9kxszvbcly6c>",
     "Rows for a 7, 14 or 30 day window are loaded twice for 10%, 30% or 100% of stores.",
     ["Make the load idempotent (merge on store and date) so a re-run cannot duplicate rows.",
      "Block publication of the mart while the uniqueness test fails, not just report it."]),
]


def write_incidents(res: dict):
    folder = config.ROOT / "docs" / "incidents"
    folder.mkdir(parents=True, exist_ok=True)
    detections = res["detections"]
    detections = detections[(detections["budget"] == res["info"]["primary_budget"])
                            & (detections["setting"] == "calibrated")]
    for scenario, filename, title, motivation, analog, actions in INCIDENTS:
        by_mag = res["summary_by_magnitude"]
        by_mag = by_mag[(by_mag["scenario"] == scenario) & (by_mag["setting"] == "calibrated")]
        rates = wide(by_mag, ["magnitude"], detection_cell)
        times = wide(by_mag, ["magnitude"], ttd_cell)
        truth = res["ground_truth"]
        truth = truth[truth["scenario"] == scenario]
        middle = "14d_30pct" if scenario == "C_duplicate_window" else "25pct"
        example = truth[truth["magnitude"] == middle].sort_values("seed").iloc[0]
        did = detections[(detections["scenario"] == scenario)
                         & (detections["magnitude"] == example["magnitude"])
                         & (detections["seed"] == example["seed"])].set_index("layer")
        lines = [f"# Blameless review: {title} (injected analog)", "",
                 "This is an injected fault on public data, not an account of the real incident.",
                 "", "## Motivation", "", motivation, "", "## What was injected", "", analog, "",
                 "## One run, step by step", "",
                 "The middle of the sweep, first seed. All sizes are in the table below.", "",
                 f"Seed {int(example['seed'])}, magnitude {example['magnitude']}: fault starts "
                 f"{str(example['start_date'])[:10]}, affects {example['segment']} "
                 f"({int(example['n_stores'])} stores, {int(example['n_rows_changed']):,} rows).", ""]
        for layer in LAYERS:
            row = did.loc[layer]
            if row["detected"]:
                why = row["first_reason"] if isinstance(row["first_reason"], str) else ""
                lines.append(f"- {NAMES[layer]}: alarmed {int(row['ttd_days'])} day(s) after the "
                             f"start" + (f" (strongest signal: {why})." if why else "."))
            else:
                lines.append(f"- {NAMES[layer]}: did not raise a new alarm within "
                             f"{config.HORIZON_DAYS} days.")
        lines += ["", "## Across all seeds", "", md_table(rates), "", "Time to detect:", "",
                  md_table(times), "", "## What I would add", ""]
        lines += [f"- {a}" for a in actions]
        (folder / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_readme(res: dict):
    path = config.ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    t = tables(res)
    info = res["info"]
    block = ["## Headline results", "", *headline(res), "",
             f"Measured with {info['seeds']} seeds per scenario and magnitude "
             f"({info['fault_runs']} fault runs), false-alarm budget {info['primary_budget']:.0%} of "
             f"2013 days, Python {info['python']} on {info['platform']}.", "",
             "### Where the custom monitor helps, and where it does not", "", *verdicts(res), ""]
    for title in ("Detection by scenario, calibrated", "Time to detect by scenario, calibrated",
                  "False alarms (no fault injected)", "Detection by scenario, default settings"):
        block += [f"### {title}", "", md_table(t[title]), ""]
    block += ["![Who catches what](results/who_catches_what.png)", "",
              "![Detection by magnitude](results/detection_calibrated.png)", "",
              "![Time to detect](results/time_to_detect.png)", "",
              "![False alarms](results/false_alarms.png)"]
    new = re.sub(r"(<!-- results:start -->).*?(<!-- results:end -->)",
                 lambda m: m.group(1) + "\n" + "\n".join(block) + "\n" + m.group(2),
                 text, flags=re.S)
    path.write_text(new, encoding="utf-8")


def main() -> int:
    res = load()
    by_magnitude = res["summary_by_magnitude"]
    chart_detection(by_magnitude, "calibrated", "detection_calibrated.png")
    chart_detection(by_magnitude, "default", "detection_default.png")
    chart_ttd(by_magnitude)
    chart_false_alarms(res["false_alarms"])
    chart_matrix(res["who_catches_what"])
    write_html(res)
    write_incidents(res)
    write_readme(res)
    print("\n".join(headline(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
