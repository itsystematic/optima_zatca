"""Every whitelisted method of the app refuses a caller who lacks the right to what it reads or
writes. Before these checks any logged-in user, a website user included, could call all of them."""

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from optima_zatca.optima_zatca.page.vat_ledger import vat_ledger
from optima_zatca.optima_zatca.page.vat_report import vat_report
from optima_zatca.optima_zatca.print_format import sales_invoice_controller
from optima_zatca.events.tests import helpers as utils
from optima_zatca.zatca import api, invoice, pdfa3, sales_order, setup
from optima_zatca.zatca import utils as zatca_utils
from optima_zatca.zatca.permissions import ZATCA_ADMIN_ROLES

WEBSITE_USER = "zatca-endpoint-web@example.com"
SALES_USER = "zatca-endpoint-sales@example.com"
ACCOUNTS_USER = "zatca-endpoint-accounts@example.com"
ZATCA_MANAGER = "zatca-endpoint-manager@example.com"


def _make_user(email, roles, user_type="System User"):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"user_type": user_type,
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
	return email


@contextmanager
def role_checks_on():
	"""Frappe 15's frappe.only_for lets every user through while in_test is set."""
	in_test = frappe.flags.in_test
	frappe.flags.in_test = False
	try:
		yield
	finally:
		frappe.flags.in_test = in_test


class TestEndpointPermissions(FrappeTestCase):
	def setUp(self):
		self.company = utils.get_company()
		_make_user(WEBSITE_USER, [], "Website User")
		_make_user(SALES_USER, ["Sales User"])
		_make_user(ACCOUNTS_USER, ["Accounts User"])
		_make_user(ZATCA_MANAGER, ["Zatca Manager"])

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def assert_refused(self, users, call):
		for user in users:
			with self.subTest(user=user):
				frappe.set_user(user)
				try:
					with self.assertRaises(frappe.PermissionError):
						call()
				finally:
					frappe.set_user("Administrator")

	# Onboarding and certificates -----------------------------------------------------------------

	def test_onboarding_and_certificate_methods_need_a_zatca_admin_role(self):
		# Catches register_company & co. reachable by any desk or portal user: they write the CSR,
		# keys and CSIDs that sign every invoice of a register.
		calls = {
			"register_company": lambda: api.register_company(),
			"get_companies_registered": api.get_companies_registered,
			"add_company_to_zatca": lambda: setup.add_company_to_zatca("Any Setting"),
			"renew_production_certificate": lambda: setup.renew_production_certificate("Any", "123345", "auth", "csr"),
		}
		for name, call in calls.items():
			with self.subTest(method=name), role_checks_on():
				self.assert_refused((WEBSITE_USER, SALES_USER, ACCOUNTS_USER), call)

	def test_zatca_manager_passes_the_role_check(self):
		# Catches the check refusing the role it is meant to let through.
		self.assertIn("Zatca Manager", ZATCA_ADMIN_ROLES)
		frappe.set_user(ZATCA_MANAGER)
		with role_checks_on():
			self.assertIsInstance(api.get_companies_registered(), list)

	def test_python_only_helpers_are_not_whitelisted(self):
		# Catches the whitelist coming back on a method only Python (setup.py, Jinja) calls.
		self.assertNotIn(api.get_production_csid, frappe.whitelisted)
		self.assertNotIn(sales_invoice_controller.zatca_sales_invoice_context, frappe.whitelisted)
		self.assertNotIn(sales_invoice_controller.get_context, frappe.whitelisted)

	def test_print_context_is_a_jinja_method(self):
		# Catches the print formats losing their context after get_context left the whitelist.
		methods = frappe.get_hooks("jinja").get("methods", [])
		self.assertIn(
			"optima_zatca.optima_zatca.print_format.sales_invoice_controller.zatca_sales_invoice_context",
			methods,
		)

	# VAT pages ------------------------------------------------------------------------------------

	def _vat_calls(self):
		dates = {"from_date": add_days(nowdate(), -30), "to_date": nowdate()}
		return {
			"vat_ledger.get_tax_accounts": lambda: vat_ledger.get_tax_accounts(self.company),
			"vat_report.get_tax_accounts": lambda: vat_report.get_tax_accounts(self.company),
			"get_vat_ledger_data": lambda: vat_ledger.get_vat_ledger_data(self.company, **dates),
			"get_vat_report_data": lambda: vat_report.get_vat_report_data(self.company, **dates),
		}

	def test_vat_pages_need_gl_entry_read(self):
		# Catches the VAT pages handing a company's tax ledger to a user who cannot read its GL.
		for name, call in self._vat_calls().items():
			with self.subTest(method=name):
				self.assert_refused((WEBSITE_USER, SALES_USER), call)

	def test_accounts_user_reads_the_vat_pages(self):
		# Catches the check refusing the users the pages are for.
		frappe.set_user(ACCOUNTS_USER)
		for name, call in self._vat_calls().items():
			with self.subTest(method=name):
				call()

	def test_vat_pages_refuse_an_account_outside_the_vat_setting(self):
		# Catches tax_account turning the page into a reader of any account's ledger.
		other_account = utils.get_receivable_account(self.company)
		with patch.object(vat_ledger, "get_tax_accounts", return_value=["Some VAT - X"]):
			with self.assertRaises(frappe.ValidationError):
				vat_ledger.get_vat_ledger_data(
					self.company, nowdate(), nowdate(), tax_account=other_account
				)
		with patch.object(vat_report, "get_tax_accounts", return_value=["Some VAT - X"]):
			with self.assertRaises(frappe.ValidationError):
				vat_report.get_vat_report_data(
					self.company, nowdate(), nowdate(), tax_account=other_account
				)

	def test_vat_page_roles_can_read_gl_entries(self):
		# Catches a Page role that would open a page whose data the role is refused.
		gl_roles = {p.role for p in frappe.get_meta("GL Entry").permissions if p.read and not p.permlevel}
		for page in ("vat_ledger", "vat_report"):
			roles = {row.role for row in frappe.get_doc("Page", page).roles}
			with self.subTest(page=page):
				self.assertTrue(roles)
				self.assertLessEqual(roles, gl_roles)

	# Sales Invoice and Sales Order methods ----------------------------------------------------------

	def test_invoice_methods_need_rights_on_the_invoice(self):
		# Catches Send to ZATCA and PDF/A-3 working on invoices the caller cannot submit or print.
		name = utils.make_sales_invoice().name
		with patch.object(pdfa3, "ZatcaPDFA3Generator") as generator, patch.object(
			invoice, "submit_sales_invoice_to_zatca"
		) as submit:
			self.assert_refused((WEBSITE_USER, SALES_USER), lambda: pdfa3.generate_pdfa3_for_invoice(name))
			self.assert_refused((WEBSITE_USER, SALES_USER), lambda: invoice.send_to_zatca(name))
		generator.assert_not_called()
		submit.assert_not_called()

	def test_prepayment_details_need_read_on_the_prepayment(self):
		# Catches get_prepayment_details returning Prepayment Invoices to a portal user.
		name = utils.make_prepayment_invoice().name
		self.assert_refused((WEBSITE_USER,), lambda: zatca_utils.get_prepayment_details(name))

	def test_item_details_need_rights_on_the_target_doctype(self):
		# Catches the get_item_details wrapper answering users who cannot fill a Sales Invoice.
		args = {"item_code": utils.get_or_create_item(), "doctype": "Sales Invoice", "company": self.company}
		self.assert_refused((WEBSITE_USER, SALES_USER), lambda: zatca_utils.get_item_details(dict(args)))

	def test_advance_invoice_needs_rights_on_both_documents(self):
		# Catches make_advance_sales_invoice mapping an order the caller may not read into an invoice
		# the caller may not create (get_mapped_doc checks both).
		name = utils.make_sales_order().name
		self.assert_refused((WEBSITE_USER, SALES_USER), lambda: sales_order.make_advance_sales_invoice(name))
