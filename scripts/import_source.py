"""One-time import of the provided workbook, with a lossless numeric CSV extract."""

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.funnel_analysis import read_source, sha256, SOURCE_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the provided original XLSX")
    args = parser.parse_args()
    if sha256(args.source) != SOURCE_SHA256:
        raise ValueError("The workbook differs from the documented source snapshot")
    target = ROOT / "data" / "raw" / "funnel_source.xlsx"
    target.parent.mkdir(parents=True, exist_ok=True)
    if args.source.resolve() != target.resolve():
        shutil.copyfile(args.source, target)
    daily = read_source(target)
    csv_path = target.with_name("daily_funnel.csv")
    daily.to_csv(csv_path, index=False, date_format="%Y-%m-%d", lineterminator="\n")
    manifest = {"source_file": "data/raw/funnel_source.xlsx", "source_sha256": sha256(target),
                "source_original_name": args.source.name, "source_sheet": "Данные воронки",
                "source_range": "A2:H57", "excluded_source_range": "A58:H58 (totals)",
                "normalized_csv": "data/raw/daily_funnel.csv", "csv_sha256": sha256(csv_path),
                "transformations": ["Russian headers mapped to English column names", "DD.MM.YYYY dates parsed to ISO 8601", "Неделя N parsed as integer N", "All six numeric counters preserved"],
                "rows": len(daily), "data_origin": "Workbook supplied with a selection case; production/synthetic status is not documented",
                "redistribution_terms": "Not specified in the supplied materials; verify before public publication"}
    (ROOT / "data" / "provenance.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Imported {len(daily)} days; source SHA-256 verified")


if __name__ == "__main__":
    main()
