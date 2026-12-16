"""Point print formats at the Jinja method that replaced the whitelisted get_context.

Templates copied from "Zatca Sales Invoice" called
frappe.call('optima_zatca.optima_zatca.print_format.sales_invoice_controller.get_context', doc=doc).
Jinja's frappe.call reaches only whitelisted methods, and get_context is no longer one, so such a
template would stop printing. This rewrites the call to zatca_sales_invoice_context(doc) in every
Print Format that still has it; the standard formats come with it already.
"""

import re

import frappe
from click import secho

OLD_CALL = re.compile(
	r"""frappe\.call\(\s*(['"])optima_zatca\.optima_zatca\.print_format\.sales_invoice_controller\.get_context\1"""
	r"""\s*,\s*doc\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)"""
)
NEW_CALL = r"zatca_sales_invoice_context(\2)"


def rewrite(html: str) -> str:
	return OLD_CALL.sub(NEW_CALL, html)


def execute():
	updated = []
	for row in frappe.get_all(
		"Print Format",
		filters={"html": ("like", "%sales_invoice_controller.get_context%")},
		fields=["name", "html"],
	):
		html = rewrite(row.html)
		if html != row.html:
			frappe.db.set_value("Print Format", row.name, "html", html, update_modified=False)
			updated.append(row.name)

	if updated:
		secho(f"Print formats moved to zatca_sales_invoice_context: {', '.join(updated)}", fg="green")
