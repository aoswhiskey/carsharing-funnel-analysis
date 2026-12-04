"""Independent checks of the supplied panel and analysis contract.

Run from the repository root with ``python -m unittest discover -s tests -v``.
No historical user-level statistical test is implied by these checks.
"""

from __future__ import annotations

import csv
from datetime import datetime
import math
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.funnel_analysis import (  # noqa: E402
    experiment_scenarios,
    load_daily,
    period_summary,
    quality_summary,
    read_source,
    reconcile_workbook,
    safe_ratio,
    sample_size_per_arm,
    sha256,
    transition_comparison,
    validate_daily,
    volume_comparison,
    weekly_summary,
    with_ratios,
)


COLUMNS = ["date", "week", "installs", "registrations", "searches", "car_views", "bookings", "first_rides"]
COUNT_COLUMNS = COLUMNS[2:]
RATIO_COLUMNS = [
    "install_to_registration", "registration_to_search", "search_to_view",
    "view_to_booking", "booking_to_ride",
]
SOURCE_DIGEST = "6f2a815e8d65818acc327978a48d5c96e4c850ef909949fad28c8e59deda6d97"


def small_panel() -> pd.DataFrame:
    """Two full calendar weeks; independent fixture with an explicit contract."""
    return pd.DataFrame({
        "date": pd.date_range("2025-01-06", periods=14, freq="D"),
        "week": [1] * 7 + [2] * 7,
        "installs": [100] * 14,
        "registrations": [80] * 14,
        "searches": [40] * 14,
        "car_views": [30] * 14,
        "bookings": [20] * 14,
        "first_rides": [10] * 14,
    })


class SourceDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = ROOT / "data" / "raw"
        workbooks = sorted(raw.glob("*.xlsx"))
        panels = sorted(raw.glob("*.csv"))
        if len(workbooks) != 1 or len(panels) != 1:
            raise AssertionError("Expected exactly one source XLSX and one daily CSV in data/raw")
        cls.workbook_path = workbooks[0]
        cls.csv_path = panels[0]
        cls.daily = load_daily(cls.csv_path)

    def test_source_file_is_the_documented_snapshot(self):
        self.assertEqual(sha256(self.workbook_path), SOURCE_DIGEST)

    def test_every_csv_record_matches_the_workbook_without_using_the_importer(self):
        # Standard csv + direct cell reading provide an independent route.
        with self.csv_path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(reader.fieldnames, COLUMNS)
            actual = list(reader)
        workbook = load_workbook(self.workbook_path, read_only=True, data_only=True)
        try:
            sheet = workbook["Данные воронки"]
            rows = list(sheet.iter_rows(min_row=2, max_row=57, max_col=8, values_only=True))
            self.assertEqual(len(actual), 56)
            for record_number, (record, source) in enumerate(zip(actual, rows), start=2):
                with self.subTest(source_row=record_number):
                    expected_date = datetime.strptime(source[0], "%d.%m.%Y").strftime("%Y-%m-%d")
                    self.assertEqual(record["date"], expected_date)
                    self.assertEqual(int(record["week"]), int(source[1].split()[-1]))
                    self.assertEqual([int(record[c]) for c in COUNT_COLUMNS], list(source[2:]))
        finally:
            workbook.close()
        pd.testing.assert_frame_equal(self.daily, read_source(self.workbook_path))

    def test_all_70_formulas_and_cached_results_reconcile(self):
        checks = reconcile_workbook(self.workbook_path, self.daily)
        self.assertEqual(len(checks), 70)
        self.assertEqual(len(checks[["sheet", "cell"]].drop_duplicates()), 70)
        self.assertEqual(checks["sheet"].value_counts().to_dict(), {"Лист1": 64, "Данные воронки": 6})
        self.assertTrue(checks["formula_match"].all())
        self.assertTrue(checks["value_match"].all())

    def test_reconciliation_rejects_a_modified_csv_value(self):
        changed = self.daily.copy()
        changed.loc[0, "installs"] += 1
        with self.assertRaises(AssertionError):
            reconcile_workbook(self.workbook_path, changed)

    def test_known_independently_audited_counts_and_ratios(self):
        self.assertEqual(self.daily[COUNT_COLUMNS].sum().tolist(), [11557, 7745, 5131, 4116, 3218, 2823])
        periods = period_summary(self.daily).set_index("period")
        self.assertEqual(periods.loc["baseline", COUNT_COLUMNS].tolist(), [8503, 5693, 4108, 3271, 2547, 2241])
        self.assertEqual(periods.loc["recent", COUNT_COLUMNS].tolist(), [3054, 2052, 1023, 845, 671, 582])
        self.assertAlmostEqual(periods.loc["baseline", "registration_to_search"], 4108 / 5693, places=14)
        self.assertAlmostEqual(periods.loc["recent", "registration_to_search"], 1023 / 2052, places=14)
        self.assertAlmostEqual(periods.loc["baseline", "install_to_ride"], 2241 / 8503, places=14)
        self.assertAlmostEqual(periods.loc["recent", "install_to_ride"], 582 / 3054, places=14)
        changes = transition_comparison(periods.reset_index()).set_index("metric")
        self.assertAlmostEqual(changes.loc["registration_to_search", "change_pp"], -22.304990328740644, places=10)
        self.assertAlmostEqual(changes.loc["install_to_ride", "change_pp"], -7.298429515342674, places=10)

    def test_weekly_counts_and_complete_monday_sunday_calendar(self):
        weekly = weekly_summary(self.daily).set_index("week")
        self.assertEqual(weekly.index.tolist(), list(range(1, 9)))
        self.assertEqual(weekly["days"].tolist(), [7] * 8)
        self.assertTrue(weekly["start_date"].dt.dayofweek.eq(0).all())
        self.assertTrue(weekly["end_date"].dt.dayofweek.eq(6).all())
        self.assertEqual(weekly.loc[1, COUNT_COLUMNS].tolist(), [1458, 953, 689, 547, 430, 374])
        self.assertEqual(weekly.loc[7, COUNT_COLUMNS].tolist(), [1526, 1021, 504, 424, 336, 283])
        self.assertEqual(weekly[COUNT_COLUMNS].sum().tolist(), self.daily[COUNT_COLUMNS].sum().tolist())

    def test_transition_product_is_an_algebraic_identity_not_a_cohort_proof(self):
        for name, summary in [("weekly", weekly_summary(self.daily)), ("period", period_summary(self.daily))]:
            for row_number, row in summary.iterrows():
                with self.subTest(summary=name, row=row_number):
                    self.assertAlmostEqual(math.prod(float(row[c]) for c in RATIO_COLUMNS), float(row["install_to_ride"]), places=14)

    def test_unequal_periods_use_daily_volumes(self):
        periods = period_summary(self.daily).set_index("period")
        self.assertEqual(periods["days"].to_dict(), {"baseline": 42, "recent": 14})
        volumes = volume_comparison(periods.reset_index()).set_index("stage")
        self.assertAlmostEqual(volumes.loc["installs", "baseline_per_day"], 8503 / 42)
        self.assertAlmostEqual(volumes.loc["installs", "recent_per_day"], 3054 / 14)
        self.assertAlmostEqual(volumes.loc["installs", "relative_change_pct"], 7.750205809714217)
        self.assertAlmostEqual(volumes.loc["first_rides", "relative_change_pct"], -22.088353413654616)
        # Raw-period totals are lower because the recent period is three times shorter.
        self.assertLess(3054, 8503)
        self.assertGreater(volumes.loc["installs", "change_per_day"], 0)


class ValidationAndAggregationTests(unittest.TestCase):
    def test_sorting_is_explicit_and_input_is_not_modified(self):
        panel = small_panel().iloc[::-1].copy()
        original = panel.copy(deep=True)
        validated = validate_daily(panel)
        self.assertTrue(validated["date"].is_monotonic_increasing)
        pd.testing.assert_frame_equal(panel, original)

    def test_missing_and_duplicate_dates_are_rejected(self):
        panel = small_panel()
        duplicate = panel.copy()
        duplicate.loc[1, "date"] = duplicate.loc[0, "date"]
        missing_value = panel.copy()
        missing_value.loc[3, "date"] = pd.NaT
        for label, bad in [("duplicate", duplicate), ("calendar gap", panel.drop(index=5)), ("missing value", missing_value)]:
            with self.subTest(case=label), self.assertRaises(ValueError):
                validate_daily(bad)

    def test_invalid_counts_and_week_labels_are_rejected(self):
        cases = [
            ("installs", -1), ("registrations", 0.5), ("searches", np.nan),
            ("car_views", np.inf), ("bookings", "not a count"), ("week", 0),
            ("week", 3), ("week", 1.5),
        ]
        for column, value in cases:
            bad = small_panel()
            # Object dtype allows deliberately invalid input on modern pandas.
            bad[column] = bad[column].astype(object)
            bad.loc[0, column] = value
            with self.subTest(column=column, value=value), self.assertRaises(ValueError):
                validate_daily(bad)

    def test_empty_wrong_schema_and_nonmidnight_dates_are_rejected(self):
        midnight = small_panel()
        midnight.loc[0, "date"] += pd.Timedelta(hours=1)
        for bad in [small_panel().iloc[:0], small_panel().drop(columns="searches"), small_panel()[COLUMNS[::-1]], midnight]:
            with self.subTest(shape=bad.shape), self.assertRaises(ValueError):
                validate_daily(bad)

    def test_nonmonotonic_stage_counts_remain_a_diagnostic(self):
        bad_order = small_panel()
        bad_order.loc[0, "searches"] = 81  # More searches than registrations; not necessarily an invalid event counter.
        validated = validate_daily(bad_order)
        placeholder_reconciliation = pd.DataFrame({"formula_match": [True], "value_match": [True]})
        quality = quality_summary(validated, placeholder_reconciliation)
        self.assertFalse(quality["stage_counts_nonincreasing_each_day"])
        self.assertEqual(len(validated), 14)

    def test_zero_denominators_are_nan_for_scalars_and_series(self):
        self.assertTrue(math.isnan(safe_ratio(0, 0)))
        self.assertTrue(math.isnan(safe_ratio(5, 0)))
        self.assertEqual(safe_ratio(3, 4), 0.75)
        result = safe_ratio(pd.Series([0, 2, 3]), pd.Series([0, 0, 4]))
        self.assertTrue(result.iloc[:2].isna().all())
        self.assertEqual(result.iloc[2], 0.75)
        all_zero = pd.DataFrame([[0] * 6], columns=COUNT_COLUMNS)
        self.assertTrue(with_ratios(all_zero)[[*RATIO_COLUMNS, "install_to_ride"]].isna().all().all())

    def test_weekly_ratio_is_ratio_of_sums_not_mean_daily_percentage(self):
        panel = pd.DataFrame([
            ["2025-01-06", 1, 100, 80, 40, 30, 20, 10],
            ["2025-01-07", 1, 10, 2, 2, 2, 1, 1],
        ], columns=COLUMNS)
        validated = validate_daily(panel)
        ratio = weekly_summary(validated).loc[0, "registration_to_search"]
        self.assertAlmostEqual(ratio, 42 / 82, places=14)
        self.assertNotAlmostEqual(ratio, (0.5 + 1.0) / 2)

    def test_period_summary_rejects_a_missing_comparison_period(self):
        with self.assertRaises(ValueError):
            period_summary(validate_daily(small_panel()))


class ExperimentPlanningTests(unittest.TestCase):
    def test_reference_sample_sizes(self):
        # Independently calculated with z(.975)=1.959963984540054 and
        # z(.8)=0.8416212335729143. Unrounded n: 9805.9962, 4355.3852, 1564.6721.
        for mde, expected in [(0.02, 9806), (0.03, 4356), (0.05, 1565)]:
            with self.subTest(mde=mde):
                self.assertEqual(sample_size_per_arm(0.5, mde), expected)

    def test_scenario_export_preserves_assumptions_and_arm_counts(self):
        scenarios = experiment_scenarios()
        self.assertEqual(scenarios["absolute_mde"].tolist(), [0.02, 0.03, 0.05])
        self.assertEqual(scenarios["participants_per_arm"].tolist(), [9806, 4356, 1565])
        self.assertEqual(scenarios["total_participants"].tolist(), [19612, 8712, 3130])
        self.assertTrue(scenarios["assumed_control_probability"].eq(0.5).all())
        self.assertTrue(scenarios["status"].str.contains("illustrative").all())

    def test_larger_effect_needs_fewer_users_and_more_power_needs_more(self):
        self.assertGreater(sample_size_per_arm(0.5, 0.02), sample_size_per_arm(0.5, 0.05))
        self.assertGreater(sample_size_per_arm(0.5, 0.03, power=0.9), sample_size_per_arm(0.5, 0.03, power=0.8))
        self.assertGreater(sample_size_per_arm(0.5, 0.03, alpha=0.01), sample_size_per_arm(0.5, 0.03, alpha=0.05))

    def test_invalid_design_parameters_are_rejected(self):
        cases = [
            {"p0": 0, "mde": 0.03}, {"p0": 1, "mde": 0.03},
            {"p0": 0.5, "mde": 0}, {"p0": 0.5, "mde": -0.02},
            {"p0": 0.99, "mde": 0.02}, {"p0": float("nan"), "mde": 0.03},
            {"p0": 0.5, "mde": float("inf")},
            {"p0": 0.5, "mde": 0.03, "alpha": 0},
            {"p0": 0.5, "mde": 0.03, "alpha": 1},
            {"p0": 0.5, "mde": 0.03, "power": 0.5},
            {"p0": 0.5, "mde": 0.03, "power": 1},
        ]
        for parameters in cases:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                sample_size_per_arm(**parameters)


if __name__ == "__main__":
    unittest.main()
