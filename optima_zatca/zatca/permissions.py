"""Who may call the app's whitelisted methods.

Every whitelisted method is reachable by any logged-in user, website and portal users included,
so each one checks its caller here before it reads or writes anything.
"""

import frappe
from frappe import _

# Onboarding and certificates: they create the CSR and keys and store the CSIDs that sign every
# invoice of a register.
ZATCA_ADMIN_ROLES = ("System Manager", "Zatca Manager")


def require_zatca_admin() -> None:
	"""Raise PermissionError unless the user may onboard registers and manage their certificates."""
	frappe.only_for(ZATCA_ADMIN_ROLES, message=True)


def check_app_permission() -> bool:
	"""Whether the apps screen shows ZATCA: to the roles the ZATCA workspace is for."""
	return frappe.session.user == "Administrator" or not set(ZATCA_ADMIN_ROLES).isdisjoint(frappe.get_roles())


def require_print_permission(doctype: str, name: str) -> None:
	"""Raise PermissionError unless the user may print the document.

	Read or print, as Frappe's own print view accepts (frappe.www.printview.validate_print_permission):
	a site whose roles have read but no print right set up still prints.
	"""
	for ptype in ("print", "read"):
		if frappe.has_permission(doctype, ptype, name):
			return
	frappe.throw(
		_("You are not permitted to print {0} {1}").format(_(doctype), frappe.bold(name)),
		frappe.PermissionError,
	)


def require_gl_read(company: str | None) -> None:
	"""Raise PermissionError unless the user may read the company's GL Entries.

	The check runs on an unsaved GL Entry of that company, so the user's role permissions and their
	User Permissions on Company both apply.
	"""
	if not company:
		frappe.throw(_("Company is required"))

	gl_entry = frappe.new_doc("GL Entry")
	gl_entry.company = company
	frappe.has_permission("GL Entry", "read", doc=gl_entry, throw=True)
