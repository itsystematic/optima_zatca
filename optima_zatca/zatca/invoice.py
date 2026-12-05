import frappe

from optima_zatca.zatca.submission_workflow import submit_sales_invoice_to_zatca


# Public API

@frappe.whitelist()
def send_to_zatca(sales_invoice_name: str) -> bool:
    """Public entry point for sending a Sales Invoice to ZATCA."""
    sales_invoice = frappe.get_doc("Sales Invoice", sales_invoice_name)
    # The same right the workflow checks after validate (_validate_before_send), checked first so
    # that a refused caller gets a PermissionError rather than an Error Log entry.
    sales_invoice.check_permission("submit")
    return submit_sales_invoice_to_zatca(sales_invoice)
