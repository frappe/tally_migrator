"""The chosen opening-balance date is the date that is checked and posted, not today.

Moving into an earlier year is the normal case for a Tally migration: the site may have a
Fiscal Year for the opening date and none for today.
"""
import unittest
from unittest import mock

import frappe

from tally_migrator.erpnext.importers import StockOpeningImporter
from tally_migrator.erpnext.importers.base import ImportResult
from tally_migrator.migration import readiness
from tally_migrator.tests.utils import TEST_PREFIX, require_company

NO_YEAR = "1900-06-15"      # no site has a Fiscal Year here


def _covered_date(company):
    """Start of the oldest active Fiscal Year of ``company``."""
    from erpnext.accounts.utils import get_fiscal_years
    return str(min(y.year_start_date for y in get_fiscal_years(company=company, as_dict=True)))


class TestReadinessFiscalYear(unittest.TestCase):
    """The result is an inline warning, never a popup: ERPNext's ``get_fiscal_year``
    calls ``msgprint`` before it raises unless it is told not to."""

    def setUp(self):
        self.company = require_company()
        self.covered = _covered_date(self.company)
        frappe.clear_messages()
        self.addCleanup(frappe.clear_messages)

    def _fiscal_year_codes(self, posting_date, today):
        with mock.patch.object(readiness.frappe.utils, "nowdate", return_value=today):
            out = readiness.check_readiness(self.company, posting_date)
        self.assertEqual(frappe.get_message_log(), [])
        return [w["code"] for w in out["warnings"] if "FISCAL_YEAR" in w["code"]]

    def test_chosen_date_is_covered_but_today_is_not(self):
        self.assertEqual(self._fiscal_year_codes(self.covered, today=NO_YEAR), [])

    def test_chosen_date_is_not_covered(self):
        self.assertEqual(
            self._fiscal_year_codes(NO_YEAR, today=self.covered), ["DATE_NO_FISCAL_YEAR"])

    def test_no_date_and_today_is_not_covered(self):
        self.assertEqual(self._fiscal_year_codes("", today=NO_YEAR), ["NO_FISCAL_YEAR"])

    def test_no_date_and_today_is_covered(self):
        self.assertEqual(self._fiscal_year_codes("", today=self.covered), [])


class TestOpeningStockDate(unittest.TestCase):
    def test_opening_stock_posts_on_the_chosen_date(self):
        company = require_company()
        date = _covered_date(company)
        warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0})
        if not warehouse:
            self.skipTest("the company has no warehouse to hold stock")
        self.addCleanup(frappe.db.rollback)
        result = ImportResult("Stock Reconciliation")
        # Nothing is kept: the importer's commit is off and the cleanup rolls back.
        with mock.patch("frappe.db.commit"):
            item = frappe.get_doc({
                "doctype": "Item", "item_code": f"{TEST_PREFIX} Opening Date Item",
                "item_group": frappe.db.get_value("Item Group", {"is_group": 0}),
                "stock_uom": "Nos", "is_stock_item": 1,
            })
            item.flags.ignore_mandatory = True      # HSN, when India Compliance is on
            item.flags.ignore_validate = True
            item.insert(ignore_permissions=True)
            importer = StockOpeningImporter(
                company, frappe.get_cached_value("Company", company, "abbr"))
            importer._post_doc(
                [{"item_code": item.name, "warehouse": warehouse, "qty": 5,
                  "valuation_rate": 10}], date, result, isolate=True)

        self.assertEqual(result.errors, [])
        ledger = frappe.get_all("Stock Ledger Entry", filters={"item_code": item.name},
                                fields=["posting_date", "qty_after_transaction"])
        self.assertEqual(
            [(str(e.posting_date), e.qty_after_transaction) for e in ledger], [(date, 5)])


if __name__ == "__main__":
    unittest.main()
