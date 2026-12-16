"""PDF/A-3 files are private: their public URL was guessable from the invoice name."""

import io
import os

import frappe
import pikepdf
from frappe.tests.utils import FrappeTestCase

from optima_zatca.patches.v16 import make_pdfa3_files_private, use_jinja_print_context
from optima_zatca.events.tests import helpers as utils
from optima_zatca.zatca.pdfa3 import ZatcaPDFA3Generator



def _pdf(title):
	"""A valid one-page PDF: File refuses a .pdf that does not parse."""
	pdf = pikepdf.new()
	pdf.add_blank_page()
	pdf.docinfo["/Title"] = title
	out = io.BytesIO()
	pdf.save(out)
	return out.getvalue()


def _pdfa3_files(invoice_name):
	return frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": "Sales Invoice",
			"attached_to_name": invoice_name,
			"attached_to_field": "ksa_einv_pdfa3",
		},
		fields=["name", "is_private", "file_url"],
	)


class TestPdfa3FilePrivacy(FrappeTestCase):
	def setUp(self):
		self.invoice = utils.make_sales_invoice()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_generated_file_is_private(self):
		# Catches the PDF/A-3 being saved public again, under /files/<invoice>_PDFA3.pdf.
		result = ZatcaPDFA3Generator(self.invoice.name)._save_file(_pdf("first"))
		self.assertTrue(result["file_url"].startswith("/private/files/"))
		files = _pdfa3_files(self.invoice.name)
		self.assertEqual(len(files), 1)
		self.assertEqual(files[0].is_private, 1)

	def test_regenerating_keeps_one_file(self):
		# Catches a second generation leaving the first file behind.
		generator = ZatcaPDFA3Generator(self.invoice.name)
		generator._save_file(_pdf("first"))
		generator._save_file(_pdf("second"))
		self.assertEqual(len(_pdfa3_files(self.invoice.name)), 1)

	def test_guest_cannot_download_the_file(self):
		# Catches a private file that Frappe would still serve to a guest.
		url = ZatcaPDFA3Generator(self.invoice.name)._save_file(_pdf("first"))["file_url"]
		file = frappe.get_doc("File", {"file_url": url})
		self.assertTrue(file.is_downloadable())
		frappe.set_user("Guest")
		self.assertFalse(file.is_downloadable())

	def test_patch_makes_existing_files_private(self):
		# Catches the patch leaving an earlier public PDF/A-3 where anyone can fetch it.
		public = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{self.invoice.name}-patch-test_PDFA3.pdf",
				"is_private": 0,
				"content": _pdf("patch"),
				"attached_to_doctype": "Sales Invoice",
				"attached_to_name": self.invoice.name,
				"attached_to_field": "ksa_einv_pdfa3",
			}
		).insert(ignore_permissions=True)
		self.assertTrue(public.file_url.startswith("/files/"))

		make_pdfa3_files_private.execute()

		public.reload()
		try:
			self.assertEqual(public.is_private, 1)
			self.assertTrue(public.file_url.startswith("/private/files/"))
			self.assertTrue(os.path.exists(public.get_full_path()))
		finally:
			# On Frappe 15 the rollback in tearDown first deletes the inserted file, then fails to
			# move it back to public/files. Remove it here and drop both callbacks.
			public._delete_file_on_disk()
			frappe.db.after_rollback.reset()


class TestPrintContextPatch(FrappeTestCase):
	def test_rewrites_the_whitelisted_call(self):
		# Catches a copied template still calling get_context through frappe.call, which Jinja only
		# allows for whitelisted methods.
		cases = {
			"{% set ctx = frappe.call('optima_zatca.optima_zatca.print_format.sales_invoice_controller.get_context', doc=doc) %}":
				"{% set ctx = zatca_sales_invoice_context(doc) %}",
			'{% set c = frappe.call("optima_zatca.optima_zatca.print_format.sales_invoice_controller.get_context" , doc = d) %}':
				"{% set c = zatca_sales_invoice_context(d) %}",
		}
		for old, new in cases.items():
			with self.subTest(old=old):
				self.assertEqual(use_jinja_print_context.rewrite(old), new)

	def test_leaves_other_calls_alone(self):
		html = "{{ frappe.call('some.other.method', doc=doc) }}"
		self.assertEqual(use_jinja_print_context.rewrite(html), html)
