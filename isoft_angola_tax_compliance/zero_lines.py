# Copyright (c) 2026, ISOFT and contributors
# For license information, please see license.txt
"""No Sales Invoice line with an amount of 0.00 when the company sends to AGT.

AGT rejects the whole invoice when one line carries neither a debit nor a
credit amount:

    E20: Combinacao nao permitida dos campos debitAmount (0), creditAmount (0)

By then the invoice is submitted and its price can no longer be changed, so it
has to be cancelled and issued again. The usual cause is an item without a
price in the invoice's price list, so the rows are named before that happens.

Applies only to companies enabled in FE Angola Company Setting, and only when
the invoice is being submitted. saft_xml submits every invoice that is not a
POS sale inside its first save (a before_save hook, after `validate` and
without `before_submit`), so for those the check has to run on save.
"""

from decimal import Decimal, InvalidOperation, ROUND_DOWN

import frappe
from frappe import _
from frappe.utils import cint, escape_html

CENT = Decimal("0.01")


def validate(doc, method=None):
	if not _is_submitting(doc) or not _sends_to_agt(doc.get("company")):
		return

	rows = [row for row in doc.get("items") or [] if sent_amount(row) == 0]
	if rows:
		frappe.throw(_message(doc, rows), title=_("Invoice Line Without Amount"))


def sent_amount(row):
	"""The line amount AGT receives: quantity x net rate, cut to 2 decimals.

	Same rule as creditAmount / debitAmount in isoft_agt_electronic_invoicing
	(registar_factura.py). `net_amount` rounds half up instead, so 0.006 would
	look like 0.01 here and still reach AGT as 0.00.
	"""
	amount = abs(_decimal(row.get("qty")) * _decimal(row.get("net_rate")))
	return amount.quantize(CENT, rounding=ROUND_DOWN)


def _decimal(value):
	try:
		return Decimal(str(value or 0))
	except InvalidOperation:
		return Decimal(0)


def _is_submitting(doc):
	if cint(doc.get("docstatus")) == 1:
		return True
	# Mirrors saft_xml's auto_submit_sales_invoice_before_insert.
	return (not cint(doc.get("is_pos")) or bool(cint(doc.get("is_return")))) and (
		"saft_xml" in frappe.get_installed_apps()
	)


def _sends_to_agt(company):
	if not company or "isoft_agt_electronic_invoicing" not in frappe.get_installed_apps():
		return False
	return bool(cint(frappe.db.get_value("FE Angola Company Setting", {"company": company}, "enabled")))


def _message(doc, rows):
	price_list = doc.get("selling_price_list")
	lines = []
	for row in rows:
		if not _decimal(row.get("qty")):
			reason = _("the quantity is zero")
		elif _decimal(row.get("price_list_rate")):
			reason = _("the discount leaves nothing to charge")
		elif price_list:
			reason = _("no price in price list {0} for {1}").format(
				escape_html(price_list), escape_html(row.get("uom") or "")
			)
		else:
			reason = _("no price")
		item = "{0} {1}".format(
			frappe.bold(escape_html(row.get("item_code") or "")), escape_html(row.get("item_name") or "")
		).strip()
		lines.append("<li>{0}</li>".format(_("Row #{0}: {1}: {2}").format(row.get("idx"), item, reason)))

	if cint(doc.get("is_return")):
		advice = _("Remove these rows from the credit note.")
	else:
		advice = _(
			"Set a price or remove these rows. For a free item, keep its normal price and give a discount below 100%, for example 99.99%."
		)
	return "{0}<ul>{1}</ul>{2}".format(
		_("AGT rejects invoices that have a line with an amount of 0.00 (error E20)."), "".join(lines), advice
	)
