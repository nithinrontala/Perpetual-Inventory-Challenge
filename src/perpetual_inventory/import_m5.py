"""Import a local M5 sales file into a category-stratified long-form panel."""

from __future__ import annotations

import argparse
from pathlib import Path

from perpetual_inventory.m5 import load_m5_series, write_m5_panel


def _find_sales_csv(download_path: Path) -> Path:
    if download_path.is_file():
        if download_path.name == "sales_train_validation.csv":
            return download_path
        raise FileNotFoundError(
            f"KaggleHub returned {download_path}, not sales_train_validation.csv"
        )
    if not download_path.is_dir():
        raise FileNotFoundError(f"KaggleHub download path does not exist: {download_path}")

    matches = sorted(download_path.rglob("sales_train_validation.csv"))
    if not matches:
        raise FileNotFoundError(
            f"sales_train_validation.csv was not found under {download_path}"
        )
    if len(matches) > 1:
        raise ValueError(
            f"multiple sales_train_validation.csv files found under {download_path}"
        )
    return matches[0]


def _download_m5_sales_csv() -> Path:
    try:
        import kagglehub
    except ImportError as error:
        raise RuntimeError(
            "KaggleHub is required for --download; install it with "
            "`python3 -m pip install -r requirements-data.txt`"
        ) from error

    download_path = Path(
        kagglehub.competition_download("m5-forecasting-accuracy")
    )
    return _find_sales_csv(download_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Download M5 with KaggleHub or convert a local "
            "sales_train_validation.csv into a one-store daily panel."
        )
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sales-csv", type=Path)
    source.add_argument(
        "--download",
        action="store_true",
        help="download M5 competition files through KaggleHub",
    )
    parser.add_argument("--output", type=Path, default=Path("data/m5_ca1_daily.csv"))
    parser.add_argument("--store", default="CA_1")
    parser.add_argument("--skus", type=int, default=1600)
    parser.add_argument("--days", type=int, default=728)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    sales_csv = _download_m5_sales_csv() if args.download else args.sales_csv
    if sales_csv is None:
        raise RuntimeError("an M5 source must be selected")
    series = load_m5_series(
        sales_csv,
        store_id=args.store,
        max_skus=args.skus,
        history_days=args.days,
        seed=args.seed,
    )
    row_count = write_m5_panel(args.output, series)
    print(
        f"Wrote {row_count:,} sales rows for {len(series):,} SKUs "
        f"from store {args.store} to {args.output}"
    )
    print("M5 sales are an observed-sales proxy, not verified unconstrained demand.")


if __name__ == "__main__":
    main()
