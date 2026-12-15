"""Read-only schema profile for the Superstore "Orders" table.

Usage (from the repo root):
    python scripts/profile_superstore.py "data/Sample - Superstore.xls"
    python scripts/profile_superstore.py data/superstore.csv

It never modifies or saves the data. It only prints aggregate checks (no customer
names or other personal values are printed). Paste the output back to review it.

Excel files need a reader:  pip install xlrd openpyxl   (.xls needs xlrd)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

EXPECTED_COLUMNS = [
    "Row ID", "Order ID", "Order Date", "Ship Date", "Ship Mode", "Customer ID",
    "Customer Name", "Segment", "Country", "City", "State", "Postal Code", "Region",
    "Product ID", "Category", "Sub-Category", "Product Name", "Sales", "Quantity",
    "Discount", "Profit",
]
REQUIRED_COLUMNS = [
    "Order ID", "Order Date", "Region", "Category", "Sub-Category", "Product ID",
    "Product Name", "Sales", "Quantity", "Discount", "Profit",
]
STABLE_CV = 0.05  # a product's unit price is "stable" if its coefficient of variation < 5%

warnings: list[str] = []


# --------------------------------------------------------------------------- #
# Small print helpers
# --------------------------------------------------------------------------- #
def section(title: str) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def info(message: str) -> None:
    print(f"[INFO] {message}")


def check(ok: bool, message: str) -> None:
    if ok:
        print(f"[ OK ] {message}")
    else:
        print(f"[WARN] {message}")
        warnings.append(message)


def counts_line(series: pd.Series, limit: int = 20) -> str:
    counts = series.value_counts(dropna=False).sort_index()
    parts = [f"{idx}: {n:,}" for idx, n in counts.head(limit).items()]
    more = f" ... (+{len(counts) - limit} more)" if len(counts) > limit else ""
    return "; ".join(parts) + more


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def find_header_row(head: pd.DataFrame) -> int | None:
    """Return the row index (within the first rows) that holds the 'Order ID' header."""
    for i in range(len(head)):
        if "Order ID" in head.iloc[i].astype(str).str.strip().tolist():
            return i
    return None


def load_table(path: Path) -> tuple[pd.DataFrame, str]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        for encoding in ("utf-8", "latin-1"):
            try:
                return pd.read_csv(path, encoding=encoding), f"CSV, encoding={encoding}"
            except UnicodeDecodeError:
                continue
        raise SystemExit("Could not decode the CSV as utf-8 or latin-1.")

    if suffix in {".xls", ".xlsx"}:
        try:
            workbook = pd.ExcelFile(path)
        except ImportError as exc:
            raise SystemExit(f"Missing Excel reader: {exc}\nInstall with: pip install xlrd openpyxl")
        names = workbook.sheet_names
        preferred = [n for n in names if n.strip().lower() == "orders"] + names
        for name in preferred:
            header_row = find_header_row(workbook.parse(name, header=None, nrows=15))
            if header_row is not None:
                df = workbook.parse(name, header=header_row)
                return df, f"Excel sheet '{name}', header at row {header_row}; sheets in file: {names}"
        raise SystemExit("No sheet has an 'Order ID' header row in its first 15 rows.")

    raise SystemExit(f"Unsupported file type: {suffix} (use .csv, .xls or .xlsx)")


def has(df: pd.DataFrame, *cols: str) -> bool:
    return all(col in df.columns for col in cols)


def to_datetime(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):  # explicit formats first: day/month order is ambiguous
        parsed = pd.to_datetime(series, format=fmt, errors="coerce")
        if parsed.notna().all():
            return parsed
    return pd.to_datetime(series, errors="coerce")


# --------------------------------------------------------------------------- #
# The nine checks
# --------------------------------------------------------------------------- #
def check_1_shape_and_columns(df: pd.DataFrame) -> None:
    section("CHECK 1: shape and exact column names")
    info(f"Shape: {df.shape[0]:,} rows x {df.shape[1]} columns")
    check(df.shape == (9994, 21), "Shape is 9,994 x 21 (the commonly documented size; other versions exist)")
    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    extra = [c for c in df.columns if c not in EXPECTED_COLUMNS]
    check(not missing, f"All 21 expected columns present (missing: {missing or 'none'})")
    if extra:
        info(f"Extra/unexpected columns: {extra}")
    info(f"Columns in file order: {list(df.columns)}")
    absent_core = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if absent_core:
        print(f"\nCannot continue: required columns missing: {absent_core}")
        sys.exit(1)


def check_2_dtypes(df: pd.DataFrame) -> None:
    section("CHECK 2: data types (dates, postal code)")
    print(df.dtypes.astype(str).to_string())
    for col in ("Order Date", "Ship Date"):
        if not has(df, col):
            continue
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            check(True, f"{col} is a real datetime column")
            continue
        check(False, f"{col} is text ({df[col].dtype}), so the date format must be explicit")
        sample = df[col].dropna().astype(str).head(3).tolist()
        info(f"  sample values: {sample}")
        for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d"):
            ok = pd.to_datetime(df[col], format=fmt, errors="coerce").notna().sum()
            info(f"  parses with {fmt}: {ok:,} of {len(df):,}")
    if has(df, "Postal Code"):
        postal = pd.to_numeric(df["Postal Code"], errors="coerce")
        if pd.api.types.is_numeric_dtype(df["Postal Code"]):
            low = int((postal < 10000).sum())
            check(low == 0, f"Postal Code is numeric; {low:,} values under 10000 likely lost a leading zero")
        else:
            info("Postal Code is stored as text (good)")


def check_3_duplicates(df: pd.DataFrame) -> None:
    section("CHECK 3: duplicates (ignoring Row ID)")
    if has(df, "Row ID"):
        check(df["Row ID"].is_unique, "Row ID is unique per row")
    body = df.drop(columns=["Row ID"], errors="ignore")
    dups = int(body.duplicated().sum())
    check(dups == 0, f"Fully duplicated rows ignoring Row ID: {dups}")
    pairs = int(df.duplicated(subset=["Order ID", "Product ID"]).sum())
    info(f"Repeated (Order ID, Product ID) pairs, which may be legitimate: {pairs}")
    info(f"Distinct Order IDs: {df['Order ID'].nunique():,} across {len(df):,} order lines")


def check_4_value_ranges(df: pd.DataFrame) -> None:
    section("CHECK 4: Sales, Quantity, Discount and Profit ranges")
    num = {c: pd.to_numeric(df[c], errors="coerce") for c in ("Sales", "Quantity", "Discount", "Profit")}
    for col, values in num.items():
        bad = int(values.isna().sum() - df[col].isna().sum())
        check(bad == 0, f"{col}: non-numeric entries = {bad}")
    check(int((num["Sales"] <= 0).sum()) == 0, f"Sales <= 0 rows: {int((num['Sales'] <= 0).sum())}")
    check(int((num["Quantity"] <= 0).sum()) == 0, f"Quantity <= 0 rows: {int((num['Quantity'] <= 0).sum())}")
    outside = int(((num["Discount"] < 0) | (num["Discount"] > 1)).sum())
    check(outside == 0, f"Discount outside 0-1 (fraction scale): {outside} rows")
    info(f"Distinct Discount values ({num['Discount'].nunique()}): {counts_line(num['Discount'])}")
    losing = num["Profit"] < 0
    info(f"Profit < 0 on {int(losing.sum()):,} lines ({losing.mean():.1%}); "
         f"min {num['Profit'].min():,.2f}, max {num['Profit'].max():,.2f}")
    total_sales, total_profit = num["Sales"].sum(), num["Profit"].sum()
    info(f"Total Sales {total_sales:,.2f}; total Profit {total_profit:,.2f}; "
         f"overall margin {total_profit / total_sales:.2%}")


def check_5_sales_is_net_of_discount(df: pd.DataFrame) -> None:
    section("CHECK 5: is Sales net of discount? (price stability per Product ID)")
    d = pd.DataFrame({
        "pid": df["Product ID"],
        "sales": pd.to_numeric(df["Sales"], errors="coerce"),
        "qty": pd.to_numeric(df["Quantity"], errors="coerce"),
        "disc": pd.to_numeric(df["Discount"], errors="coerce"),
    }).dropna()
    d = d[(d["sales"] > 0) & (d["qty"] > 0) & (d["disc"] < 1)]
    d["net_unit"] = d["sales"] / (d["qty"] * (1 - d["disc"]))  # if Sales is net: list price
    d["gross_unit"] = d["sales"] / d["qty"]                    # if Sales is gross: list price
    stats = d.groupby("pid").agg(
        n=("sales", "size"),
        net_mean=("net_unit", "mean"), net_std=("net_unit", "std"),
        gross_mean=("gross_unit", "mean"), gross_std=("gross_unit", "std"),
    )
    multi = stats[stats["n"] >= 2].copy()
    if multi.empty:
        info("No product appears on 2+ lines, so this test cannot be run.")
        return
    multi["net_cv"] = multi["net_std"] / multi["net_mean"]
    multi["gross_cv"] = multi["gross_std"] / multi["gross_mean"]
    net_share = float((multi["net_cv"] < STABLE_CV).mean())
    gross_share = float((multi["gross_cv"] < STABLE_CV).mean())
    info(f"Products with 2+ lines tested: {len(multi):,}")
    info(f"Hypothesis A (Sales is NET of discount):  stable price for {net_share:.1%} of products; "
         f"median CV {multi['net_cv'].median():.3f}")
    info(f"Hypothesis B (Sales is GROSS):            stable price for {gross_share:.1%} of products; "
         f"median CV {multi['gross_cv'].median():.3f}")
    if net_share - gross_share >= 0.10:
        print("[ OK ] Evidence favours A: Sales looks NET of discount. (Evidence, not proof; list prices can change over time.)")
    elif gross_share - net_share >= 0.10:
        check(False, "Evidence favours B: Sales may be GROSS. Do NOT use Sales / (1 - Discount) as list revenue.")
    else:
        check(False, "Inconclusive: neither hypothesis clearly fits. Do not assume Sales is net or gross.")


def check_6_categoricals(df: pd.DataFrame) -> None:
    section("CHECK 6: regions, countries, segments, categories")
    for col in ("Region", "Country", "Segment", "Category", "Ship Mode"):
        if has(df, col):
            info(f"{col} ({df[col].nunique()}): {counts_line(df[col])}")
    if has(df, "Region"):
        check(df["Region"].nunique() == 4, f"Region has 4 distinct values (found {df['Region'].nunique()})")
    if has(df, "Country"):
        info("Country is constant; drop it from the analysis" if df["Country"].nunique() == 1
             else "Country has several values; regional logic may need a country level")
    info(f"Sub-Category ({df['Sub-Category'].nunique()}): {sorted(df['Sub-Category'].dropna().unique())}")
    for col in ("State", "City"):
        if has(df, col):
            info(f"{col}: {df[col].nunique():,} distinct values")
    if has(df, "Customer ID", "Segment"):
        multi_segment = int((df.groupby("Customer ID")["Segment"].nunique() > 1).sum())
        info(f"Distinct Customer IDs: {df['Customer ID'].nunique():,}")
        check(multi_segment == 0, f"Customers appearing in more than one Segment: {multi_segment}")


def check_7_products(df: pd.DataFrame) -> None:
    section("CHECK 7: Product ID vs Product Name")
    ids, names = df["Product ID"].nunique(), df["Product Name"].nunique()
    info(f"Distinct Product IDs: {ids:,}; distinct Product Names: {names:,}")
    many_names = int((df.groupby("Product ID")["Product Name"].nunique() > 1).sum())
    many_ids = int((df.groupby("Product Name")["Product ID"].nunique() > 1).sum())
    check(many_names == 0, f"Product IDs mapped to more than one Product Name: {many_names}")
    check(many_ids == 0, f"Product Names mapped to more than one Product ID: {many_ids}")
    many_cats = int((df.groupby("Product ID")[["Category", "Sub-Category"]].nunique() > 1).any(axis=1).sum())
    check(many_cats == 0, f"Product IDs in more than one Category/Sub-Category: {many_cats}")
    lines = df.groupby("Product ID").size()
    info(f"Order lines per Product ID: median {lines.median():.0f}, max {lines.max()}; "
         f"{(lines < 5).mean():.0%} of products have fewer than 5 lines")


def check_8_dates(df: pd.DataFrame) -> None:
    section("CHECK 8: date ranges")
    order = to_datetime(df["Order Date"])
    check(int(order.isna().sum()) == 0, f"Unparseable Order Dates: {int(order.isna().sum())}")
    info(f"Order Date range: {order.min():%Y-%m-%d} to {order.max():%Y-%m-%d}")
    if has(df, "Ship Date"):
        ship = to_datetime(df["Ship Date"])
        info(f"Ship Date range:  {ship.min():%Y-%m-%d} to {ship.max():%Y-%m-%d}")
        early = int((ship < order).sum())
        check(early == 0, f"Rows shipped before they were ordered: {early}")
    by_year = order.dt.year.value_counts().sort_index()
    info("Order lines per year: " + "; ".join(f"{int(y)}: {n:,}" for y, n in by_year.items()))


def check_9_missing(df: pd.DataFrame) -> None:
    section("CHECK 9: missing values and stray whitespace")
    nulls = df.isna().sum()
    nulls = nulls[nulls > 0]
    check(nulls.empty, "No missing values" if nulls.empty else f"Missing values: {nulls.to_dict()}")
    messy: dict[str, int] = {}
    for col in df.select_dtypes(include=["object", "string"]).columns:
        text = df[col].dropna().astype(str)
        count = int((text != text.str.strip()).sum() + (text.str.strip() == "").sum())
        if count:
            messy[col] = count
    check(not messy, "No leading/trailing whitespace or blank strings" if not messy
          else f"Whitespace or blank strings found: {messy}")


# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Superstore schema profile")
    parser.add_argument("path", type=Path, help="path to the .xls, .xlsx or .csv file")
    args = parser.parse_args(argv)
    if not args.path.is_file():
        print(f"File not found: {args.path}", file=sys.stderr)
        return 1

    df, source = load_table(args.path)
    df.columns = [str(c).strip() for c in df.columns]
    print(f"File: {args.path.name}\nLoaded as: {source}")

    check_1_shape_and_columns(df)
    check_2_dtypes(df)
    check_3_duplicates(df)
    check_4_value_ranges(df)
    check_5_sales_is_net_of_discount(df)
    check_6_categoricals(df)
    check_7_products(df)
    check_8_dates(df)
    check_9_missing(df)

    section("SUMMARY")
    if warnings:
        print(f"{len(warnings)} warning(s):")
        for message in warnings:
            print(f"  - {message}")
    else:
        print("No warnings.")
    print("\nNothing was modified or saved. Paste this whole output back for review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
