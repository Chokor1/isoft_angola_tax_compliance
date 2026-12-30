"""Amounts in words are always in Portuguese, and do not end in "only.".

Printed invoices must read the same whatever language the user works in.
"""
import frappe

from isoft_angola_tax_compliance.patching import wrap


def _in_words(original, integer, in_million=True):
	from num2words import num2words

	integer = int(integer)
	try:
		words = num2words(integer, lang="pt")
	except (NotImplementedError, OverflowError):
		words = num2words(integer, lang="en")
	return words.replace("-", " ")


def _money_in_words(original, number, main_currency=None, fraction_currency=None):
	words = original(number, main_currency, fraction_currency)
	only = " " + frappe._("only.")
	return words[: -len(only)] if words.endswith(only) else words


def apply(*args, **kwargs):
	from frappe.utils import data

	wrap(data, "in_words", _in_words)
	wrap(data, "money_in_words", _money_in_words)
