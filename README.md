# Retail Sales & Profitability Analysis

End-to-end exploratory and diagnostic profitability analysis of retail order data (Superstore schema), designed with modular Python engineering practices, schema validation, and automated unit tests.

## Business Objective
Identify key revenue and profit drivers across product categories, regions, and discount tiers—specifically diagnosing how heavy discounting erodes margins and drives loss-making orders.

## Project Structure
```text
retail-sales-profitability-analysis/
├── data/
│   └── sample_sales.csv          # Schema-compliant starter retail dataset
├── scripts/
│   └── profile_superstore.py     # Read-only 9-point schema & data quality profiler
├── sales_analysis.py             # Core validation, KPI, and profitability aggregation module
├── test_sales_analysis.py        # Unit test suite (unittest)
├── .gitignore
└── README.md
