"""Tax rows added when items change on a submitted order, or come from the till.

An order may mix VAT rates. ERPNext adds one tax row with the rate of the new item, which
then also applies to items without a rate of their own. Here the row has rate 0 and keeps
the rate and amount of each item instead.
"""
import json

import frappe
from frappe.utils import flt

from isoft_angola_tax_compliance.patching import wrap


def _add_taxes_from_tax_template(original, child_item, parent_doc, db_insert=True):
	if not child_item.get("item_tax_rate") or not frappe.db.get_single_value(
		"Accounts Settings", "add_taxes_from_item_tax_template"
	):
		return

	for account, rate in json.loads(child_item.get("item_tax_rate")).items():
		row = next((t for t in parent_doc.get("taxes") or [] if t.account_head == account), None)
		if row:
			_set_item_detail(row, child_item, flt(rate))
			continue

		row = parent_doc.append("taxes", {})
		row.update({
			"description": str(account).split(" - ")[0],
			"charge_type": "On Net Total",
			"account_head": account,
			"rate": 0,
		})
		if parent_doc.doctype == "Purchase Order":
			row.update({"category": "Total", "add_deduct_tax": "Add"})
		_set_item_detail(row, child_item, flt(rate))
		if db_insert:
			row.db_insert()


def _set_item_detail(row, item, rate):
	try:
		details = json.loads(row.get("item_wise_tax_detail") or "{}")
	except ValueError:
		details = {}
	details[item.get("item_code")] = [rate, flt(flt(item.get("amount")) * rate / 100, 2)]
	row.item_wise_tax_detail = json.dumps(details)


def apply(*args, **kwargs):
	from erpnext.controllers import accounts_controller

	wrap(accounts_controller, "add_taxes_from_tax_template", _add_taxes_from_tax_template)
