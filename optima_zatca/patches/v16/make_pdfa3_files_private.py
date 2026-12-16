"""Make every PDF/A-3 file private.

They used to be saved public as /files/<invoice>_PDFA3.pdf, a URL anyone can guess from the
invoice name. Saving the File with is_private set moves the file to private/files and updates the
other File rows that share it (frappe File.handle_is_private_changed). The invoice field is set
here too, because File only updates fields the Sales Invoice meta declares and this app does not
declare ksa_einv_pdfa3 on every site.

The QR image (ksa_einv_qr) stays public: print formats render it by URL.
"""

import frappe
from click import secho


def execute():
	has_invoice_column = frappe.db.has_column("Sales Invoice", "ksa_einv_pdfa3")
	files = frappe.get_all(
		"File",
		filters={"attached_to_field": "ksa_einv_pdfa3", "is_private": 0, "is_folder": 0},
		fields=["name", "attached_to_doctype", "attached_to_name", "file_url"],
	)

	moved = failed = 0
	for row in files:
		try:
			file = frappe.get_doc("File", row.name)
			file.is_private = 1
			file.save(ignore_permissions=True)
		except Exception:
			failed += 1
			frappe.log_error(title=f"Optima ZATCA: could not make PDF/A-3 file {row.name} private")
			continue

		if has_invoice_column and row.attached_to_doctype == "Sales Invoice" and row.attached_to_name:
			frappe.db.set_value(
				"Sales Invoice",
				{"name": row.attached_to_name, "ksa_einv_pdfa3": row.file_url},
				"ksa_einv_pdfa3",
				file.file_url,
				update_modified=False,
			)
		moved += 1

	if files:
		secho(f"PDF/A-3 files made private: {moved}, failed (see Error Log): {failed}", fg="yellow" if failed else "green")
