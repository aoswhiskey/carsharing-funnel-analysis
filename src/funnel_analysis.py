"""Data validation, descriptive summaries and illustrative experiment planning.

Historical counts have no user identifiers. Ratios here are NOT verified cohort
conversion probabilities. No historical binomial tests or intervals are computed.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd
from openpyxl import load_workbook

STAGES = ["installs", "registrations", "searches", "car_views", "bookings", "first_rides"]
LABELS = ["Установки", "Регистрации", "Открыли поиск", "Просмотрели авто", "Забронировали", "Первая поездка"]
TRANSITIONS = ["install_to_registration", "registration_to_search", "search_to_view", "view_to_booking", "booking_to_ride"]
TRANSITION_LABELS = ["Установка → регистрация", "Регистрация → поиск", "Поиск → просмотр", "Просмотр → бронь", "Бронь → первая поездка"]
SOURCE_HEADERS = ["Дата", "Неделя", *LABELS]
DAILY_COLUMNS = ["date", "week", *STAGES]
SOURCE_SHA256 = "6f2a815e8d65818acc327978a48d5c96e4c850ef909949fad28c8e59deda6d97"
BOUNDARY = pd.Timestamp("2025-02-17")
PERIOD_LABELS = {"baseline": "Недели 1–6", "recent": "Недели 7–8"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_ratio(numerator, denominator):
    """An undefined ratio stays NaN, rather than becoming a false zero."""
    if isinstance(denominator, pd.Series):
        return numerator / denominator.replace(0, np.nan)
    return numerator / denominator if denominator else np.nan


def validate_daily(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate the daily-panel contract; never silently fill or drop records."""
    if list(frame.columns) != DAILY_COLUMNS:
        raise ValueError(f"Expected columns in order: {DAILY_COLUMNS}")
    if frame.empty:
        raise ValueError("The daily panel is empty")
    result = frame.copy()
    result["date"] = pd.to_datetime(result["date"], format="%Y-%m-%d", errors="raise")
    if result["date"].isna().any() or result["date"].duplicated().any():
        raise ValueError("Missing or duplicate dates")
    if not result["date"].eq(result["date"].dt.normalize()).all():
        raise ValueError("Dates must have day precision")
    for column in ["week", *STAGES]:
        values = pd.to_numeric(result[column], errors="raise")
        if values.isna().any() or not np.isfinite(values).all():
            raise ValueError(f"Missing or non-finite value in {column}")
        if (values < 0).any() or (values % 1 != 0).any():
            raise ValueError(f"Counts/week must be non-negative integers: {column}")
        result[column] = values.astype("int64")
    result = result.sort_values("date").reset_index(drop=True)
    dates = pd.date_range(result["date"].min(), result["date"].max(), freq="D")
    if len(dates) != len(result) or not (result["date"].to_numpy() == dates.to_numpy()).all():
        raise ValueError("Missing calendar dates; do not impute unobserved days")
    first_monday = result["date"].min() - pd.Timedelta(days=result["date"].min().weekday())
    expected_weeks = ((result["date"] - first_monday).dt.days // 7 + 1)
    if not result["week"].eq(expected_weeks).all():
        raise ValueError("Week labels disagree with Monday–Sunday calendar weeks")
    return result


def read_source(path: Path) -> pd.DataFrame:
    """Read only source rows A2:H57; exclude the totals/formula row."""
    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        sheet = workbook["Данные воронки"]
        if list(next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))) != SOURCE_HEADERS:
            raise ValueError("Unexpected XLSX source schema")
        records = list(sheet.iter_rows(min_row=2, max_row=57, values_only=True))
        if sheet["A58"].value != "ИТОГО":
            raise ValueError("Expected the documented totals row at A58")
        frame = pd.DataFrame(records, columns=DAILY_COLUMNS)
        frame["date"] = pd.to_datetime(frame["date"], format="%d.%m.%Y", errors="raise").dt.strftime("%Y-%m-%d")
        frame["week"] = frame["week"].str.extract(r"^Неделя ([1-8])$", expand=False)
        return validate_daily(frame)
    finally:
        workbook.close()


def load_daily(path: Path) -> pd.DataFrame:
    return validate_daily(pd.read_csv(path))


def with_ratios(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    for index, name in enumerate(TRANSITIONS):
        result[name] = safe_ratio(result[STAGES[index + 1]], result[STAGES[index]])
    result["install_to_ride"] = safe_ratio(result["first_rides"], result["installs"])
    return result


def weekly_summary(daily: pd.DataFrame) -> pd.DataFrame:
    grouped = daily.groupby("week", sort=True)
    counts = grouped[STAGES].sum()
    dates = grouped["date"].agg(start_date="min", end_date="max", days="size")
    return with_ratios(dates.join(counts).reset_index())


def period_summary(daily: pd.DataFrame) -> pd.DataFrame:
    assigned = daily.assign(period=np.where(daily["date"] < BOUNDARY, "baseline", "recent"))
    rows = []
    for period in PERIOD_LABELS:
        part = assigned.loc[assigned["period"] == period]
        if part.empty:
            raise ValueError(f"Missing comparison period: {period}")
        rows.append({"period": period, "start_date": part["date"].min(), "end_date": part["date"].max(),
                     "days": len(part), **part[STAGES].sum().to_dict()})
    result = with_ratios(pd.DataFrame(rows))
    for stage in STAGES:
        result[stage + "_per_day"] = result[stage] / result["days"]
    return result


def transition_comparison(periods: pd.DataFrame) -> pd.DataFrame:
    indexed = periods.set_index("period")
    rows = []
    for i, key in enumerate([*TRANSITIONS, "install_to_ride"]):
        old, new = indexed.loc["baseline", key], indexed.loc["recent", key]
        rows.append({"metric": key, "label": TRANSITION_LABELS[i] if i < 5 else "Установка → первая поездка",
                     "baseline_ratio": old, "recent_ratio": new,
                     "change_pp": (new - old) * 100,
                     "relative_change_pct": (new / old - 1) * 100 if old else np.nan})
    return pd.DataFrame(rows)


def volume_comparison(periods: pd.DataFrame) -> pd.DataFrame:
    indexed = periods.set_index("period")
    rows = []
    for stage, label in zip(STAGES, LABELS):
        old, new = indexed.loc["baseline", stage + "_per_day"], indexed.loc["recent", stage + "_per_day"]
        rows.append({"stage": stage, "label": label, "baseline_per_day": old, "recent_per_day": new,
                     "change_per_day": new - old, "relative_change_pct": (new / old - 1) * 100 if old else np.nan})
    return pd.DataFrame(rows)


def reconcile_workbook(path: Path, daily: pd.DataFrame) -> pd.DataFrame:
    """Check every original formula/cached result against independent Python sums.

    Formula text is verified, not evaluated by openpyxl. This is NOT a native
    Excel recalculation test. Snapshot caches are compared to fresh arithmetic.
    """
    source = read_source(path)
    pd.testing.assert_frame_equal(daily, source, check_dtype=False)
    weekly = weekly_summary(daily).set_index("week")
    formula_book = load_workbook(path, data_only=False, read_only=True)
    value_book = load_workbook(path, data_only=True, read_only=True)
    checks = []

    def check(sheet, cell, expected_formula, expected_value):
        formula = formula_book[sheet][cell].value
        cached = value_book[sheet][cell].value
        checks.append({"sheet": sheet, "cell": cell, "formula": formula,
                       "expected_formula": expected_formula, "cached_value": cached,
                       "python_value": float(expected_value), "formula_match": formula == expected_formula,
                       "value_match": bool(cached is not None and math.isclose(float(cached), float(expected_value), rel_tol=0, abs_tol=1e-10))})

    try:
        for i, stage in enumerate(STAGES):
            column = chr(ord("C") + i)
            check("Данные воронки", f"{column}58", f"=SUM({column}2:{column}57)", daily[stage].sum())
        for week in range(1, 9):
            row, first, last = week + 1, 2 + (week - 1) * 7, 8 + (week - 1) * 7
            for i, stage in enumerate(STAGES):
                original_column, summary_column = chr(ord("C") + i), chr(ord("B") + i)
                check("Лист1", f"{summary_column}{row}", f"=SUM('Данные воронки'!{original_column}{first}:{original_column}{last})", weekly.loc[week, stage])
            check("Лист1", f"H{row}", f"=ROUND(D{row}/C{row}*100,1)", round(weekly.loc[week, "registration_to_search"] * 100, 1))
            check("Лист1", f"I{row}", f"=ROUND(G{row}/B{row}*100,1)", round(weekly.loc[week, "install_to_ride"] * 100, 1))
    finally:
        formula_book.close()
        value_book.close()
    return pd.DataFrame(checks)


def quality_summary(daily: pd.DataFrame, reconciliation: pd.DataFrame) -> dict:
    counts = daily[STAGES].to_numpy()
    return {"rows": len(daily), "start_date": str(daily["date"].min().date()),
            "end_date": str(daily["date"].max().date()), "unique_dates": int(daily["date"].nunique()),
            "missing_values": int(daily.isna().sum().sum()),
            "days_per_week": {str(k): int(v) for k, v in daily.groupby("week").size().items()},
            "stage_counts_nonincreasing_each_day": bool((counts[:, 1:] <= counts[:, :-1]).all()),
            "monotonicity_note": "Observed diagnostic only; does not establish common users, cohorts or event uniqueness.",
            "zero_denominator_days": {stage: int((daily[stage] == 0).sum()) for stage in STAGES[:-1]},
            "source_formula_checks": len(reconciliation),
            "source_formulas_match": bool(reconciliation["formula_match"].all()),
            "source_cached_values_match": bool(reconciliation["value_match"].all()),
            "historical_inference": "descriptive aggregates only; no user-level significance tests or binomial intervals"}


def sample_size_per_arm(p0: float, mde: float, alpha: float = .05, power: float = .8) -> int:
    """Illustrative equal-arm two-sided normal approximation, NOT data inference.

    Independent Bernoulli user outcomes; pooled variance under H0 and unpooled
    under H1. MDE is a planning alternative, not a rollout/CI threshold.
    """
    p1 = p0 + mde
    if not (0 < p0 < p1 < 1 and 0 < alpha < 1 and .5 < power < 1):
        raise ValueError("Invalid design parameters")
    pooled = (p0 + p1) / 2
    z_alpha = NormalDist().inv_cdf(1 - alpha / 2)
    z_power = NormalDist().inv_cdf(power)
    n = (z_alpha * math.sqrt(2 * pooled * (1 - pooled))
         + z_power * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2 / mde ** 2
    return math.ceil(n)


def experiment_scenarios() -> pd.DataFrame:
    rows = []
    for mde in [.02, .03, .05]:
        n = sample_size_per_arm(.50, mde)
        rows.append({"assumed_control_probability": .50, "absolute_mde": mde,
                     "assumed_treatment_probability": .50 + mde, "alpha_two_sided": .05,
                     "power": .8, "participants_per_arm": n, "total_participants": 2 * n,
                     "status": "illustrative assumptions; not historical cohort estimates"})
    return pd.DataFrame(rows)
