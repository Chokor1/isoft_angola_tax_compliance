# Copyright (c) 2026, ISOFT and contributors
# For license information, please see license.txt
"""Copy the fork's old `tax_withholding_category` into this app's own field.

ERPNext no longer has that field on Item and Sales Invoice Item. The column keeps
its data, but a document mapped from an old one (a credit note, for example) copies
only fields that exist, so it would lose the category and withhold nothing.

Only fills an empty field: the engine already reads the two as the same thing.
"""

import frappe

FIELDS = (
	("Item", "atc_tax_withholding_category"),
	("Sales Invoice Item", "atc_withholding_category"),
)
LEGACY = "tax_withholding_category"


def execute():
	for doctype, field in FIELDS:
		if not (frappe.db.has_column(doctype, LEGACY) and frappe.db.has_column(doctype, field)):
			continue

		frappe.db.sql(
			"""update `tab{0}` set `{1}` = `{2}`
			where ifnull(`{1}`, '') = '' and ifnull(`{2}`, '') != ''""".format(doctype, field, LEGACY)
		)
