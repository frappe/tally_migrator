"""The accounts-frozen date check works on ERPNext v15 and on v16.

v15 keeps one date in Accounts Settings (``acc_frozen_upto``); v16 keeps it on each
Company (``accounts_frozen_till_date``). Accounts Settings is a Single and has no table,
so ``frappe.db.has_column`` raises on it: the v15 path must ask the meta instead.
CI installs v16 only, so the v15 shape is set up with mocks here.
"""
import datetime
import unittest
from unittest import mock

import frappe

from tally_migrator.migration import readiness

COMPANY = "Any Company"


class TestAccountsFrozenDate(unittest.TestCase):
    def _codes(self, posting_date, *, company_field, single_field, frozen):
        """Codes raised for ``posting_date`` on an ERPNext that has the given fields."""
        real_has_column = frappe.db.has_column

        def has_column(doctype, column):
            if (doctype, column) == ("Company", "accounts_frozen_till_date"):
                return company_field
            return real_has_column(doctype, column)      # a Single raises, as on a site

        meta = mock.Mock()
        meta.has_field.side_effect = lambda f: single_field and f == "acc_frozen_upto"
        with mock.patch.object(frappe.db, "has_column", side_effect=has_column), \
             mock.patch.object(readiness.frappe, "get_meta", return_value=meta), \
             mock.patch.object(frappe.db, "get_value", return_value=frozen), \
             mock.patch.object(frappe.db, "get_single_value", return_value=frozen), \
             mock.patch("erpnext.accounts.utils.get_fiscal_year"):
            return [i["code"] for i in readiness._opening_date_issues(COMPANY, posting_date)]

    def test_has_column_raises_on_accounts_settings(self):
        # Why the v15 path must not call has_column.
        with self.assertRaises(frappe.db.TableMissingError):
            frappe.db.has_column("Accounts Settings", "acc_frozen_upto")

    def test_v15_date_inside_frozen_period_warns(self):
        v15 = dict(company_field=False, single_field=True, frozen=datetime.date(2025, 3, 31))
        self.assertEqual(self._codes("2025-03-31", **v15), ["DATE_FROZEN"])
        self.assertEqual(self._codes("2025-04-01", **v15), [])

    def test_v15_without_a_frozen_date(self):
        self.assertEqual(self._codes(
            "2025-04-01", company_field=False, single_field=True, frozen=None), [])

    def test_v16_date_inside_frozen_period_warns(self):
        v16 = dict(company_field=True, single_field=False, frozen=datetime.date(2025, 3, 31))
        self.assertEqual(self._codes("2025-03-31", **v16), ["DATE_FROZEN"])
        self.assertEqual(self._codes("2025-04-01", **v16), [])

    def test_neither_field_is_skipped(self):
        self.assertEqual(self._codes(
            "2025-04-01", company_field=False, single_field=False,
            frozen=datetime.date(2025, 12, 31)), [])


if __name__ == "__main__":
    unittest.main()
