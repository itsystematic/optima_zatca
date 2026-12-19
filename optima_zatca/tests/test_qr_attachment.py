"""The QR image of a submitted Sales Invoice can't be deleted: its print shows the file."""

import os
from unittest.mock import patch

import frappe
from frappe.core.doctype.file.file import File
from frappe.desk.form.utils import remove_attach
from frappe.tests.utils import FrappeTestCase

from optima_zatca.events.tests import helpers as utils
from optima_zatca.zatca.utils import create_qr_code_for_invoice


class TestQrAttachment(FrappeTestCase):
	def setUp(self):
		utils.set_zatca_main_settings(phase="Phase Two", enable_cancel_invoice=1, enable_delete_invoice=1)

	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_cache()

	def make_invoice(self, submit=True):
		invoice = utils.make_sales_invoice(
			sales_invoice_type="Normal",
			sent_to_zatca=1,
			clearance_or_reporting="CLEARED",
			submit=submit,
		)
		return invoice, self.attach_qr(invoice)

	def attach_qr(self, invoice):
		# A random payload, so no other File shares the image and keeps it on disk.
		url = create_qr_code_for_invoice(invoice.name, frappe.generate_hash(length=20))
		invoice.db_set("ksa_einv_qr", url)
		return self.get_qr_file(invoice)

	def get_qr_file(self, invoice):
		return frappe.get_doc(
			"File",
			{
				"attached_to_doctype": "Sales Invoice",
				"attached_to_name": invoice.name,
				"attached_to_field": "ksa_einv_qr",
			},
		)

	def assert_kept(self, file, delete):
		"""`delete` is refused before Frappe's own on_trash, which may delete the image from
		the disk at once; a rollback would not bring it back."""
		with patch.object(File, "on_trash") as frappe_on_trash:
			self.assertRaises(frappe.ValidationError, delete)
		frappe_on_trash.assert_not_called()
		self.assertTrue(frappe.db.exists("File", file.name))
		self.assertTrue(os.path.exists(file.get_full_path()))

	def test_delete_doc_keeps_the_qr_of_a_submitted_invoice(self):
		# Catches an exception for Administrator, or for code that ignores permissions.
		_, qr = self.make_invoice()
		self.assert_kept(qr, lambda: frappe.delete_doc("File", qr.name, ignore_permissions=True, force=True))

	def test_form_remove_button_keeps_the_qr_of_a_submitted_invoice(self):
		# Catches the route behind the attachment's remove button going around the check.
		_, qr = self.make_invoice()
		with patch.object(frappe.local, "form_dict", frappe._dict(fid=qr.name)):
			self.assert_kept(qr, remove_attach)

	def test_other_attachments_of_a_submitted_invoice_can_be_deleted(self):
		# Catches the check protecting every attachment of the invoice.
		invoice, _ = self.make_invoice()
		other = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "optima-zatca-test.txt",
				"content": frappe.generate_hash(length=20),
				"attached_to_doctype": "Sales Invoice",
				"attached_to_name": invoice.name,
			}
		).insert(ignore_permissions=True)
		frappe.delete_doc("File", other.name)
		self.assertFalse(frappe.db.exists("File", other.name))

	def test_qr_of_a_draft_invoice_can_be_deleted(self):
		# Catches the check ignoring the invoice's status.
		_, qr = self.make_invoice(submit=False)
		frappe.delete_doc("File", qr.name)
		self.assertFalse(frappe.db.exists("File", qr.name))

	def test_cancelled_invoice_is_deleted_with_its_qr(self):
		# Catches the check blocking the delete of an invoice through its attachments.
		invoice, qr = self.make_invoice()
		invoice.reload()
		invoice.cancel()
		frappe.delete_doc("Sales Invoice", invoice.name, force=True)
		self.assertFalse(frappe.db.exists("Sales Invoice", invoice.name))
		self.assertFalse(frappe.db.exists("File", qr.name))

	def test_sending_again_replaces_the_qr(self):
		# Catches the check stopping the app from replacing its own QR.
		invoice, first = self.make_invoice()
		second = self.attach_qr(invoice)
		self.assertNotEqual(first.name, second.name)
		self.assertFalse(frappe.db.exists("File", first.name))
