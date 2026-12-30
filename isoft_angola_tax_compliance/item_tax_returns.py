"""Return account on Item Tax Template: a return posts its VAT to that account.

Each row of an Item Tax Template may name a Tax Return Account (34541 on sales, 34542 on
purchases). Credit and debit notes then use it in place of the row's normal account.

ERPNext works out an item's tax accounts in get_item_tax_map(company, template), which does
not know what document it is for. The document reaches the call just before it,
get_item_tax_template(args, item, out), so `apply()` notes there whether it is a return and
get_item_tax_map uses the note once. Runs from before_request / before_job; idempotent.
"""
import functools
import json

import frappe
from frappe.utils import cint

_MARK = "_isoft_item_tax_returns"
_FLAG = "isoft_item_tax_is_return"
RETURN_DOCTYPES = ("Sales Invoice", "Purchase Invoice")


def tax_map(company, item_tax_template, as_json=True, is_return=False):
	result = {}
	if item_tax_template:
		for row in frappe.get_cached_doc("Item Tax Template", item_tax_template).taxes:
			account = (row.get("tax_return_account") if is_return else None) or row.tax_type
			if frappe.get_cached_value("Account", account, "company") == company:
				result[account] = row.tax_rate
	return json.dumps(result) if as_json else result


@frappe.whitelist()
def get_item_tax_map(company, item_tax_template, as_json=True, is_return=False):
	"""The desk's call. It sends booleans as text ("false"), so they are read as such."""
	return tax_map(company, item_tax_template, _to_bool(as_json), _to_bool(is_return))


def _to_bool(value):
	if isinstance(value, str):
		return value.strip().lower() in ("1", "true", "yes")
	return bool(value)


def apply(*args, **kwargs):
	from erpnext.stock import get_item_details as module

	if getattr(module.get_item_tax_map, _MARK, False):
		return

	original_template = module.get_item_tax_template
	original_map = module.get_item_tax_map

	@functools.wraps(original_template)
	def get_item_tax_template(args, item, out):
		frappe.local.flags[_FLAG] = bool(
			cint(args.get("is_return")) and args.get("doctype") in RETURN_DOCTYPES
		)
		return original_template(args, item, out)

	@functools.wraps(original_map)
	def get_item_tax_map(company, item_tax_template, as_json=True):
		if frappe.local.flags.pop(_FLAG, False):
			return tax_map(company, item_tax_template, as_json, is_return=True)
		return original_map(company, item_tax_template, as_json=as_json)

	setattr(get_item_tax_map, _MARK, True)
	module.get_item_tax_template = get_item_tax_template
	module.get_item_tax_map = get_item_tax_map
