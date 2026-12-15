"""Unit tests for sales_analysis.py."""
import unittest
import pandas as pd
from sales_analysis import (
    DataValidationError,
    validate_and_clean,
    summarize_kpis,
    breakdown_by,
)


class TestSalesAnalysis(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_df = pd.DataFrame([
            {
                "Order ID": "CA-2024-001", "Order Date": "01/15/2024", "Region": "West",
                "Category": "Technology", "Sub-Category": "Phones", "Product ID": "TEC-01",
                "Product Name": "Phone A", "Sales": 500.0, "Quantity": 2, "Discount": 0.0, "Profit": 100.0,
            },
            {
                "Order ID": "CA-2024-002", "Order Date": "02/20/2024", "Region": "East",
                "Category": "Furniture", "Sub-Category": "Tables", "Product ID": "FUR-01",
                "Product Name": "Table B", "Sales": 300.0, "Quantity": 1, "Discount": 0.4, "Profit": -60.0,
            },
        ])

    def test_validate_and_clean_success(self) -> None:
        cleaned = validate_and_clean(self.sample_df)
        self.assertEqual(len(cleaned), 2)
        self.assertIn("Profit Margin", cleaned.columns)
        self.assertIn("Discount Tier", cleaned.columns)
        self.assertAlmostEqual(cleaned.iloc[0]["Profit Margin"], 0.20)

    def test_missing_column_raises_error(self) -> None:
        bad_df = self.sample_df.drop(columns=["Profit"])
        with self.assertRaises(DataValidationError):
            validate_and_clean(bad_df)

    def test_invalid_discount_raises_error(self) -> None:
        bad_df = self.sample_df.copy()
        bad_df.loc[0, "Discount"] = 1.5
        with self.assertRaises(DataValidationError):
            validate_and_clean(bad_df)

    def test_non_positive_sales_raises_error(self) -> None:
        bad_df = self.sample_df.copy()
        bad_df.loc[0, "Sales"] = 0.0
        with self.assertRaises(DataValidationError):
            validate_and_clean(bad_df)

    def test_summarize_kpis(self) -> None:
        cleaned = validate_and_clean(self.sample_df)
        kpis = summarize_kpis(cleaned)
        self.assertEqual(kpis["total_orders"], 2)
        self.assertEqual(kpis["total_sales"], 800.0)
        self.assertEqual(kpis["total_profit"], 40.0)
        self.assertEqual(kpis["overall_margin_pct"], 5.0)
        self.assertEqual(kpis["loss_making_lines"], 1)

    def test_breakdown_by_category(self) -> None:
        cleaned = validate_and_clean(self.sample_df)
        cat_summary = breakdown_by(cleaned, "Category")
        self.assertEqual(list(cat_summary["Category"]), ["Technology", "Furniture"])
        self.assertEqual(cat_summary.iloc[0]["Total_Profit"], 100.0)
        self.assertEqual(cat_summary.iloc[1]["Loss_Lines"], 1)


if __name__ == "__main__":
    unittest.main()
