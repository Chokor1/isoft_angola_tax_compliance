"""Replacing an ERPNext / Frappe function at runtime, for the places v13 has no hook in.

`wrap(owner, name, wrapper)` puts `wrapper(original, *args, **kwargs)` in place of
`owner.name`. Modules that imported the function by name keep their own reference to the
old one, so those are updated too. Each target is wrapped once per process and wrapper,
which makes it safe to call from before_request and before_job every time.
"""
import functools
import inspect
import sys

_MARK = "_isoft_wrapper"  # shared with isoft_customization/patching.py, the same helper


def wrap(owner, name, wrapper):
	original = getattr(owner, name)
	layer = original
	while layer is not None:  # other apps may have wrapped it again after us
		if getattr(layer, _MARK, None) is wrapper:
			return
		layer = getattr(layer, "__wrapped__", None)

	@functools.wraps(original)
	def wrapped(*args, **kwargs):
		return wrapper(original, *args, **kwargs)

	setattr(wrapped, _MARK, wrapper)
	# frappe.call passes only the arguments a function names, so it must see the real ones.
	wrapped.__signature__ = inspect.signature(original)
	setattr(owner, name, wrapped)
	if not isinstance(owner, type):
		_replace_imported_copies(name, original, wrapped)
	_keep_whitelisted(original, wrapped)


def _replace_imported_copies(name, original, wrapped):
	for module in list(sys.modules.values()):
		# vars(), not getattr: some libraries load themselves on attribute access.
		names = getattr(module, "__dict__", None)
		if names and names.get(name) is original:
			names[name] = wrapped


def _keep_whitelisted(original, wrapped):
	"""A function the browser may call stays callable, with the same HTTP methods."""
	import frappe

	if original in frappe.whitelisted:
		_add(frappe.whitelisted, wrapped)
		if original in frappe.guest_methods:
			_add(frappe.guest_methods, wrapped)
		if original in frappe.xss_safe_methods:
			_add(frappe.xss_safe_methods, wrapped)
		methods = frappe.allowed_http_methods_for_whitelisted_func.get(original)
		if methods:
			frappe.allowed_http_methods_for_whitelisted_func[wrapped] = methods


def _add(collection, function):
	(collection.add if isinstance(collection, set) else collection.append)(function)
