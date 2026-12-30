# Copyright (c) 2026, ISOFT and contributors
# For license information, please see license.txt
"""Install / migrate hooks.

The engine has no settings doctype: it applies to any company whose country is
Angola, because retencao na fonte and IVA cativo are Angolan law rather than a
preference. Installing on a site with no Angolan company therefore changes
nothing.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from isoft_angola_tax_compliance.custom_fields import get_custom_fields

# This app's Frappe module, as named in modules.txt.
MODULE = "Isoft Angola Tax Compliance"


def after_install():
	setup_custom_fields()
	allow_account_number_edit()
	set_tax_form_defaults()
	remove_retired_doctypes()
	hide_superseded_core_fields()
	adopt_closing_configuration_profiles()
	seed_from_legacy_configuration()
	seed_angola_defaults()


def after_migrate():
	setup_custom_fields()
	allow_account_number_edit()
	set_tax_form_defaults()
	remove_retired_doctypes()
	hide_superseded_core_fields()
	adopt_closing_configuration_profiles()
	seed_from_legacy_configuration()


def allow_account_number_edit():
	"""ERPNext locks the number once the account exists; our accountants complete it on the form."""
	make_property_setter("Account", "account_number", "read_only", 0, "Check", validate_fields_for_doctype=False)


# How ISOFT sets up tax on the forms: (doctype, field, property, value, property type).
TAX_FORM_DEFAULTS = [
	# Every line carries its VAT template, and tax rows follow from it.
	("Quotation Item", "item_tax_template", "reqd", 1, "Check"),
	("Sales Invoice Item", "item_code", "reqd", 1, "Check"),
	("Sales Taxes and Charges", "charge_type", "read_only", 1, "Check"),
	("Sales Taxes and Charges", "rate", "read_only", 1, "Check"),
	("Sales Taxes and Charges", "tax_amount", "read_only", 1, "Check"),
	("Item Tax", "minimum_net_rate", "hidden", 1, "Check"),
	("Item Tax", "minimum_net_rate", "read_only", 1, "Check"),
	("Item Tax", "maximum_net_rate", "hidden", 1, "Check"),
	("Item Tax", "maximum_net_rate", "read_only", 1, "Check"),
	# AGT takes no discount on the total with VAT.
	("POS Profile", "apply_discount_on", "default", "Net Total", "Text"),
	("POS Profile", "apply_discount_on", "read_only", 1, "Check"),
	("POS Profile", "tax_category", "reqd", 1, "Check"),
	("Customer Credit Limit", "credit_limit", "options", "Company:company:default_currency", "Text"),
]


def set_tax_form_defaults():
	"""Where a site set one of these itself, in Customize Form, its choice stays."""
	for doctype, fieldname, prop, value, prop_type in TAX_FORM_DEFAULTS:
		if frappe.get_meta(doctype).has_field(fieldname) and not frappe.db.exists(
			"Property Setter", {"doc_type": doctype, "field_name": fieldname, "property": prop}
		):
			make_property_setter(doctype, fieldname, prop, value, prop_type, validate_fields_for_doctype=False)


# Doctypes this app used to ship and has since dropped. Deleting the folder does
# not delete the DocType record, and a standard doctype whose Python module is
# gone makes Frappe raise ImportError the moment anyone opens its list view --
# the same failure the abandoned `Tax Withholding` doctype causes. Removing them
# here keeps the app from leaving that trap behind.
RETIRED_DOCTYPES = [
	# Replaced by the country rule: any company in Angola is subject to
	# withholding, so there was nothing left for this to configure.
	"Angola Tax Compliance Settings",
	# Recorded the legacy figure beside the new one during the cutover. The
	# legacy path no longer exists, so there is nothing to compare against.
	"Withholding Comparison Log",
	# Was the profile table on ERPNext's Period Closing Voucher, back when the
	# Angolan closing ran as a second "closing method" inside that core doctype.
	# Period Closing Voucher has been restored to stock and the closing now lives
	# in Angola Closing Voucher, which carries its own profile table.
	"Pro Closing Voucher Profiles",
]


def remove_retired_doctypes():
	removed = []
	for doctype in RETIRED_DOCTYPES:
		if not frappe.db.exists("DocType", doctype):
			continue

		# delete_doc drops the table itself; issuing DDL here as well would trip
		# Frappe's implicit-commit guard during migrate.
		frappe.delete_doc("DocType", doctype, force=True, ignore_permissions=True)
		removed.append(doctype)

	if removed:
		frappe.db.commit()
		print(f"  Angola withholding: removed retired doctype(s) {removed}")

	return removed


# Closing Configuration Profile and its source-accounts child table used to ship
# inside ERPNext's Accounts module, because the closing they drive was patched
# into Period Closing Voucher. Both now belong to this app. The doctype names are
# unchanged, so every existing profile and its rows survive the move untouched.
ADOPTED_DOCTYPES = [
	"Closing Configuration Profile",
	"Closing Configuration Profile Source Accounts",
]


def adopt_closing_configuration_profiles():
	"""Re-home the closing profile doctypes and give existing rows a company.

	Idempotent: both steps are no-ops once they have been applied.
	"""
	moved = []
	for doctype in ADOPTED_DOCTYPES:
		if not frappe.db.exists("DocType", doctype):
			continue
		if frappe.db.get_value("DocType", doctype, "module") == MODULE:
			continue
		frappe.db.set_value("DocType", doctype, "module", MODULE, update_modified=False)
		moved.append(doctype)

	if moved:
		print(f"  Angola closing: moved {moved} into {MODULE}")

	backfilled = backfill_profile_company()

	if moved or backfilled:
		frappe.db.commit()


def backfill_profile_company():
	"""Give pre-existing profiles the company of their destination account.

	`company` is mandatory on the profile now, so a profile left without one
	could not be saved again. The destination account is mandatory and carries a
	company, which makes it the reliable source.
	"""
	if not frappe.db.exists("DocType", "Closing Configuration Profile"):
		return []

	if "company" not in frappe.db.get_table_columns("Closing Configuration Profile"):
		# The doctype has not been synced yet; the next migrate will come back here.
		return []

	rows = frappe.db.sql(
		"""
		select p.name, a.company
		from `tabClosing Configuration Profile` p
		join `tabAccount` a on a.name = p.destination_account
		where ifnull(p.company, '') = '' and ifnull(a.company, '') != ''
		""",
		as_dict=True,
	)
	for row in rows:
		frappe.db.set_value(
			"Closing Configuration Profile", row.name, "company", row.company, update_modified=False
		)

	if rows:
		print(f"  Angola closing: set company on {len(rows)} closing profile(s)")

	return [row.name for row in rows]


# Core ERPNext fields this app supersedes, hidden via Property Setter rather
# than removed: they belong to upstream TDS/TCS, which is simply not the Angolan
# mechanism. Hiding is reversible and touches no ERPNext file.
SUPERSEDED_FIELDS = [
	# Was gated on the fork's `withholding_tax` select. That select is gone, so
	# the field became permanently visible and sits confusingly next to the
	# `Angolan Withholding` table that actually drives the engine.
	("Customer", "tax_withholding_category"),
	# The fork showed it only for `withholding_tax` = "Party Based", which no site uses.
	("Supplier", "tax_withholding_category"),
]


def hide_superseded_core_fields():
	for doctype, fieldname in SUPERSEDED_FIELDS:
		if not frappe.db.exists("DocType", doctype):
			continue

		field = frappe.get_meta(doctype, cached=False).get_field(fieldname)
		if not field or field.get("is_custom_field"):
			# Absent, or owned by someone else -- leave it alone.
			continue

		make_property_setter(
			doctype, fieldname, "hidden", 1, "Check", validate_fields_for_doctype=False
		)

	frappe.clear_cache()


def seed_from_legacy_configuration():
	"""Build the Tax Withholding Categories and customer rows from the old setup.

	Runs on every install and every migrate, so `bench update` alone is enough --
	no one has to remember a manual step, and a company or customer configured
	after the first deploy still gets picked up. The seeding is idempotent and
	additive, and it never changes a company's mode, so repeating it is free and
	changes no accounting.

	This replaced the one-shot patches: a patch that has already been logged
	never runs again, which is exactly how the first (broken) seeding stayed
	invisible on an updated site.
	"""
	# Imported here rather than at module scope: this runs during install, when
	# the app's own doctypes may not be importable yet on a fresh site.
	from isoft_angola_tax_compliance.migrate_legacy import autorun

	if not frappe.db.exists("DocType", "Party Tax Withholding"):
		return None

	return autorun()


def seed_angola_defaults():
	"""Tax categories, IVA item tax templates and the withholding categories.

	Install only, after the legacy seeding so a company's legacy accounts win over
	the defaults. Deliberately not run on migrate: on a site already in use, which
	templates exist is the accountant's decision, not something an update should
	revisit. See angola_setup/defaults.py.
	"""
	from isoft_angola_tax_compliance.angola_setup.defaults import setup_site

	try:
		return setup_site()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(frappe.get_traceback(), "Angola tax defaults")
		print("  !! Angola tax defaults: seeding FAILED. Nothing was changed by it.")
		return None


def setup_custom_fields():
	frappe.clear_cache()

	fields, skipped = filter_conflicting_fields(get_custom_fields())

	for name in skipped:
		print(f"  skipping custom field {name}: a DocField of that name already exists")

	if fields:
		create_custom_fields(fields, ignore_validate=True)
		renumber_custom_fields(fields)

	frappe.db.commit()
	return {"created": sorted(fields), "skipped": skipped}


def renumber_custom_fields(fields):
	"""Make each Custom Field's `idx` follow the order it is declared in.

	Frappe places custom fields by walking them **sorted by idx** and inserting
	each one after its `insert_after` target -- but it only does two passes
	(`Meta.sort_fields`: `for i in range(2)`). A field whose anchor has not been
	placed yet is left over, and anything still unplaced after the second pass
	is dumped at the end of the form.

	Our Tax Withholding Category fields form a chain a dozen long, each anchored
	on the previous one. That resolves in a single pass only while `idx` runs in
	the same order as the chain -- and it does not, because `create_custom_fields`
	assigns `idx` per creation and this app has added fields over several
	releases. The result was `atc_customer_type` landing last, inside a section
	whose `depends_on` hid it entirely.

	Declaration order in `custom_fields.py` is the chain order, so numbering to
	match makes the first pass sufficient.
	"""
	for doctype, definitions in fields.items():
		for position, df in enumerate(definitions, start=1):
			name = frappe.db.get_value(
				"Custom Field", {"dt": doctype, "fieldname": df["fieldname"]}, "name"
			)
			if name:
				frappe.db.set_value("Custom Field", name, "idx", position, update_modified=False)

		# Browsers cache the form layout by DocType.modified, which adding or
		# moving a Custom Field does not touch; bump it or the old layout stays.
		frappe.db.set_value("DocType", doctype, "modified", frappe.utils.now(), update_modified=False)
		frappe.clear_cache(doctype=doctype)


def filter_conflicting_fields(fields):
	"""Drop definitions whose fieldname is already a core DocField.

	Two of this app's fields -- `apply_tax_withholding_on_service` and
	`total_tax_withholding_amount` -- exist as DocFields on installs whose
	ERPNext still carries the old in-core withholding customization. Frappe
	refuses to create a Custom Field over an existing DocField, which would
	otherwise abort the whole install.

	Skipping them is correct rather than merely tolerant: the field is already
	present and writable, so the engine works unchanged. Once the DocField is
	removed from ERPNext, the next `bench migrate` finds the name free and
	creates the Custom Field, taking ownership with no further action.

	Custom Fields this app already created are NOT skipped -- they are updated,
	so definition changes still propagate.
	"""
	filtered = {}
	skipped = []

	for doctype, definitions in fields.items():
		if not frappe.db.exists("DocType", doctype):
			skipped.append(f"{doctype} (doctype not installed)")
			continue

		meta = frappe.get_meta(doctype, cached=False)
		keep = []

		for df in definitions:
			existing = meta.get_field(df["fieldname"])
			if existing and not existing.get("is_custom_field"):
				skipped.append(f"{doctype}.{df['fieldname']}")
				continue
			keep.append(df)

		if keep:
			filtered[doctype] = keep

	return filtered, skipped
