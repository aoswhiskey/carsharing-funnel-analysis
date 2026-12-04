"""Rebuild all descriptive results and static figures from the bundled data."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.funnel_analysis import (SOURCE_SHA256, sha256, load_daily, with_ratios,
    weekly_summary, period_summary, transition_comparison, volume_comparison,
    reconcile_workbook, quality_summary, experiment_scenarios)
from src.plots import build_figures


def reproduce():
    source = ROOT / "data/raw/funnel_source.xlsx"
    csv_path = ROOT / "data/raw/daily_funnel.csv"
    manifest = json.loads((ROOT / "data/provenance.json").read_text(encoding="utf-8"))
    if sha256(source) != SOURCE_SHA256 or sha256(csv_path) != manifest["csv_sha256"]:
        raise ValueError("Bundled source data differ from the documented snapshot")
    daily = load_daily(csv_path)
    weekly = weekly_summary(daily)
    periods = period_summary(daily)
    transitions = transition_comparison(periods)
    volumes = volume_comparison(periods)
    reconciliation = reconcile_workbook(source, daily)
    if not reconciliation[["formula_match", "value_match"]].all().all():
        raise ValueError("Excel formula/cache reconciliation failed")
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    tables = {"daily_metrics": with_ratios(daily), "weekly_metrics": weekly,
              "period_metrics": periods, "transition_comparison": transitions,
              "volume_comparison": volumes, "source_reconciliation": reconciliation,
              "experiment_scenarios": experiment_scenarios()}
    for name, table in tables.items():
        table.to_csv(results / f"{name}.csv", index=False, date_format="%Y-%m-%d", float_format="%.12g", lineterminator="\n")
    quality = quality_summary(daily, reconciliation)
    (results / "data_quality.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_figures(daily, weekly, transitions, volumes, ROOT / "reports/figures")
    print(f"Rebuilt {len(tables)} CSV tables, quality checks and 4 figures")
    return tables


if __name__ == "__main__":
    reproduce()
