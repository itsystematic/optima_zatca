import frappe
from frappe import _
from frappe.core.doctype.file.file import File


class CustomFile(File):
	"""Keeps the QR image of a submitted Sales Invoice, whose print shows the file.

	Not a doc_event: those run after File.on_trash, which deletes the image from the disk at once.
	"""

	def on_trash(self):
		self.refuse_to_delete_submitted_invoice_qr()
		super().on_trash()

	def refuse_to_delete_submitted_invoice_qr(self):
		if self.attached_to_doctype != "Sales Invoice" or self.attached_to_field != "ksa_einv_qr":
			return
		if frappe.db.get_value("Sales Invoice", self.attached_to_name, "docstatus") == 1:
			frappe.throw(_("The ZATCA QR code of a submitted invoice cannot be deleted."), title=_("ZATCA"))
