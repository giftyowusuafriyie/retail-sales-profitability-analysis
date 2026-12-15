"""Modular retail sales & profitability analysis for Superstore-schema datasets."""
from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd


class DataValidationError(Exception):
    """Raised when input retail data fails schema or value validation."""


REQUIRED_COLUMNS = [
    "Order ID", "Order Date", "Region", "Category", "Sub-Category",
    "Product ID", "Product Name", "Sales", "Quantity", "Discount", "Profit",
]


def load_sales_data(filepath: str | Path) -> pd.DataFrame:
    """Load CSV or Excel sales data with encoding fallback."""
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"Dataset not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        for encoding in ("utf-8", "latin-1"):
            try:
                df = pd.read_csv(path, encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise DataValidationError("Could not decode CSV using utf-8 or latin-1.")
    elif suffix in {".xls", ".xlsx"}:
        df = pd.read_excel(path, sheet_name="Orders")
    else:
        raise DataValidationError(f"Unsupported file format: {suffix}")

    df.columns = [str(c).strip() for c in df.columns]
    return df


def validate_and_clean(df: pd.DataFrame) -> pd.DataFrame:
    """Validate schema, enforce types, drop exact duplicates, and derive margin metrics."""
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise DataValidationError(f"Missing required columns: {missing}")

    cleaned = df.copy()
    if "Row ID" in cleaned.columns:
        cleaned = cleaned.drop_duplicates(subset=[c for c in cleaned.columns if c != "Row ID"])
    else:
        cleaned = cleaned.drop_duplicates()

    for col in ("Sales", "Quantity", "Discount", "Profit"):
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    if cleaned[["Sales", "Quantity", "Discount", "Profit"]].isna().any().any():
        raise DataValidationError("Non-numeric values found in Sales, Quantity, Discount, or Profit.")

    if (cleaned["Sales"] <= 0).any():
        raise DataValidationError("Sales must be strictly positive (> 0).")
    if (cleaned["Quantity"] <= 0).any():
        raise DataValidationError("Quantity must be strictly positive (> 0).")
    if ((cleaned["Discount"] < 0) | (cleaned["Discount"] > 1)).any():
        raise DataValidationError("Discount must be within [0, 1].")

    cleaned["Order Date"] = pd.to_datetime(cleaned["Order Date"], format="%m/%d/%Y", errors="coerce")
    if cleaned["Order Date"].isna().any():
        raise DataValidationError("Unparseable Order Date values; expected MM/DD/YYYY.")

    cleaned["Order Year"] = cleaned["Order Date"].dt.year
    cleaned["Profit Margin"] = cleaned["Profit"] / cleaned["Sales"]
    cleaned["Discount Tier"] = pd.cut(
        cleaned["Discount"],
        bins=[-0.001, 0.0, 0.2, 1.0],
        labels=["No Discount (0%)", "Moderate (1-20%)", "Heavy (>20%)"],
    )
    return cleaned


def summarize_kpis(df: pd.DataFrame) -> dict[str, float | int]:
    """Compute top-level executive profitability KPIs."""
    total_sales = float(df["Sales"].sum())
    total_profit = float(df["Profit"].sum())
    loss_orders = int((df["Profit"] < 0).sum())
    return {
        "total_orders": int(df["Order ID"].nunique()),
        "total_lines": int(len(df)),
        "total_sales": round(total_sales, 2),
        "total_profit": round(total_profit, 2),
        "overall_margin_pct": round((total_profit / total_sales) * 100, 2),
        "loss_making_lines": loss_orders,
        "loss_rate_pct": round((loss_orders / len(df)) * 100, 2),
    }


def breakdown_by(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    """Aggregate Sales, Profit, Margin %, and Loss Lines by a chosen dimension."""
    if group_col not in df.columns:
        raise DataValidationError(f"Column '{group_col}' not found in dataframe.")

    grouped = (
        df.groupby(group_col, observed=False)
        .agg(
            Order_Lines=("Order ID", "count"),
            Total_Sales=("Sales", "sum"),
            Total_Profit=("Profit", "sum"),
            Avg_Discount=("Discount", "mean"),
            Loss_Lines=("Profit", lambda s: int((s < 0).sum())),
        )
        .reset_index()
    )
    grouped["Profit_Margin_Pct"] = (grouped["Total_Profit"] / grouped["Total_Sales"]) * 100
    return grouped.sort_values("Total_Profit", ascending=False).round(2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Retail Sales & Profitability Analysis")
    parser.add_argument(
        "data_path",
        nargs="?",
        default="data/sample_sales.csv",
        help="Path to CSV/Excel dataset (default: data/sample_sales.csv)",
    )
    args = parser.parse_args(argv)

    raw_df = load_sales_data(args.data_path)
    clean_df = validate_and_clean(raw_df)
    kpis = summarize_kpis(clean_df)

    print("=== EXECUTIVE KPIs ===")
    for key, val in kpis.items():
        print(f"  {key}: {val}")

    print("\n=== PROFITABILITY BY CATEGORY ===")
    print(breakdown_by(clean_df, "Category").to_string(index=False))

    print("\n=== PROFITABILITY BY DISCOUNT TIER ===")
    print(breakdown_by(clean_df, "Discount Tier").to_string(index=False))

    print("\n=== PROFITABILITY BY REGION ===")
    print(breakdown_by(clean_df, "Region").to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
