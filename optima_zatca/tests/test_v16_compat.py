"""What Frappe / ERPNext 16 expect of the app's desk entries, print formats and overrides."""

import inspect
import json
import os
from unittest.mock import patch

import frappe
from frappe import get_app_path
from frappe.tests import UnitTestCase

from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice
from optima_zatca.overrides.sales_invoice import CustomSalesInvoice
from optima_zatca.zatca import pdfa3


def _app_json(*parts):
	with open(get_app_path("optima_zatca", *parts)) as f:
		return json.load(f)


class TestDeskEntries(UnitTestCase):
	def test_workspace_is_standard(self):
		# Catches the workspace going back to standard=0, which app updates never reach.
		workspace = _app_json("optima_zatca", "workspace", "zatca", "zatca.json")
		self.assertEqual(workspace["standard"], 1)
		self.assertEqual(workspace["type"], "Workspace")

	def test_sidebar_links_resolve(self):
		# Catches a sidebar entry that points at a renamed or missing doctype, report, page or workspace.
		sidebar = _app_json("optima_zatca", "sidebar", "zatca", "zatca.json")
		self.assertEqual(sidebar["standard"], 1)
		for item in sidebar["items"]:
			if item["type"] != "Link":
				continue
			with self.subTest(item=item["label"]):
				if item["link_type"] == "URL":
					self.assertTrue(item["url"].startswith("/"))
				else:
					self.assertTrue(frappe.db.exists(item["link_type"], item["link_to"]))

	def test_apps_screen_routes_to_the_workspace(self):
		# Catches the apps screen tile pointing anywhere but the ZATCA workspace.
		hooks = frappe.get_hooks(app_name="optima_zatca")
		self.assertEqual(hooks["app_home"], ["/desk/zatca"])
		entry = hooks["add_to_apps_screen"][0]
		self.assertEqual(entry["route"], "/desk/zatca")
		self.assertTrue(os.path.exists(get_app_path("optima_zatca", "public", "images", "it-logo.webp")))


class TestPrintAndOverrides(UnitTestCase):
	def test_pdfa3_format_names_a_v16_generator(self):
		# Catches "weasyprint": Frappe 16's pdf_generator options are case-sensitive.
		options = frappe.get_meta("Print Format").get_field("pdf_generator").options.split("\n")
		generator = _app_json("optima_zatca", "print_format", "pdfa3", "pdfa3.json")["pdf_generator"]
		self.assertIn(generator, options)

	def test_pdfa3_module_does_not_import_weasyprint(self):
		# Catches a top-level import: without Pango on the server, importing pdfa3 would fail.
		self.assertNotIn("HTML", vars(pdfa3))
		self.assertNotIn("weasyprint", vars(pdfa3))

	def test_no_client_footer_images(self):
		# Catches the hardcoded footer files of one client coming back.
		with open(inspect.getsourcefile(pdfa3)) as f:
			self.assertNotIn("sese_footer", f.read())

	def test_public_images_are_inlined_private_are_not(self):
		# Catches WeasyPrint getting a /files/ URL it cannot fetch, or a private file reaching the PDF.
		generator = pdfa3.ZatcaPDFA3Generator.__new__(pdfa3.ZatcaPDFA3Generator)
		html = '<img src="/files/footer.png"><img class="x" src="/private/files/secret.png">'
		with patch.object(pdfa3.ZatcaPDFA3Generator, "_get_base64_image", return_value="data:image/png;base64,AA") as read:
			out = generator._inline_public_images(html)
		self.assertIn('src="data:image/png;base64,AA"', out)
		self.assertIn('src="/private/files/secret.png"', out)
		read.assert_called_once_with("/files/footer.png")

	def test_gl_entries_override_matches_erpnext(self):
		# Catches the override's parameter drifting from ERPNext's, which callers pass by name.
		self.assertEqual(
			list(inspect.signature(CustomSalesInvoice.get_gl_entries).parameters),
			list(inspect.signature(SalesInvoice.get_gl_entries).parameters),
		)
