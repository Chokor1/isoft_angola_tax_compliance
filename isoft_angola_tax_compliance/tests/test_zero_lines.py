# Copyright (c) 2026, ISOFT and contributors
# For license information, please see license.txt
"""Zero-amount invoice lines (AGT error E20). Nothing is saved or sent.

    bench --site <site> run-tests --app isoft_angola_tax_compliance \
        --module isoft_angola_tax_compliance.tests.test_zero_lines
"""

import unittest
from decimal import Decimal
from unittest import mock

import frappe

from isoft_angola_tax_compliance import zero_lines

AGT = "isoft_agt_electronic_invoicing"


def row(idx=1, qty=1, net_rate=100, price_list_rate=100, **kw):
	return frappe._dict(
		idx=idx, qty=qty, net_rate=net_rate, price_list_rate=price_list_rate,
		item_code="ITEM-%s" % idx, item_name="Item", uom="CX", **kw
	)


def invoice(items, **kw):
	doc = frappe._dict(company="C", docstatus=1, is_pos=0, is_return=0, selling_price_list="Wholesale")
	doc.update(kw)
	doc["items"] = items
	return doc


class TestZeroLines(unittest.TestCase):
	def run_validate(self, doc, enabled=1, apps=("saft_xml", AGT)):
		with mock.patch.object(frappe, "get_installed_apps", return_value=list(apps)), \
				mock.patch.object(frappe.db, "get_value", return_value=enabled):
			zero_lines.validate(doc)

	def assertBlocked(self, doc, **kw):
		with self.assertRaises(frappe.ValidationError) as caught:
			self.run_validate(doc, **kw)
		return str(caught.exception)

	def test_names_only_the_zero_rows(self):
		# the shape of FT FT7926S97761N/121: token prices plus one unpriced kit
		message = self.assertBlocked(invoice([
			row(1, 2, 0.09, 877.2), row(2, 11, 0.03, 307.02), row(12, 1, 0, 0),
		]))
		self.assertIn("ITEM-12", message)
		self.assertIn("Wholesale", message)
		self.assertNotIn("ITEM-1<", message)
		self.assertNotIn("ITEM-2", message)

	def test_priced_invoice_passes(self):
		self.run_validate(invoice([row(1), row(2, 1, 0.01, 100)]))

	def test_amount_is_cut_not_rounded(self):
		self.assertEqual(zero_lines.sent_amount(row(qty=1, net_rate=0.006)), Decimal("0.00"))
		self.assertEqual(zero_lines.sent_amount(row(qty=2, net_rate=0.005)), Decimal("0.01"))
		self.assertEqual(zero_lines.sent_amount(row(qty=-3, net_rate=10)), Decimal("30.00"))

	def test_credit_note(self):
		self.run_validate(invoice([row(1, -1)], is_return=1))
		self.assertBlocked(invoice([row(1, -1, 0, 0)], is_return=1))

	def test_drafts(self):
		zero = [row(1, 1, 0, 0)]
		# a POS draft can be saved, and is stopped when it is submitted
		self.run_validate(invoice(zero, docstatus=0, is_pos=1))
		self.assertBlocked(invoice(zero, docstatus=1, is_pos=1))
		# saft_xml submits the others on their first save; without it they are drafts
		self.assertBlocked(invoice(zero, docstatus=0))
		self.run_validate(invoice(zero, docstatus=0), apps=(AGT,))

	def test_only_companies_that_send_to_agt(self):
		zero = [row(1, 1, 0, 0)]
		self.run_validate(invoice(zero), enabled=0)
		self.run_validate(invoice(zero), enabled=None)
		self.run_validate(invoice(zero), apps=("saft_xml",))
