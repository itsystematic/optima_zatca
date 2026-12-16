"""The bundled sample invoices must never carry a real company's certificate, private key or
identity. The onboarding fills all of them at run time from the register's own Optima Zatca Setting
(demo.get_public_info and demo.get_company_info), so a value left in the file only leaks."""

import json
import os
import unittest

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Samples", "Invoices", "sales_invoices.json")

FILLED_AT_RUN_TIME = (
	"X509SerialNumber",
	"X509IssuerName",
	"DigestValue",
	"Certificate",
	"SignatureInformation",
	"private_key",
	"public_key",
)


class TestSampleInvoicesCarryNoKeys(unittest.TestCase):
	def setUp(self):
		with open(SAMPLES, encoding="utf-8") as file:
			self.raw = file.read()
		self.invoices = json.loads(self.raw)["Invoices"]

	def test_the_file_holds_no_private_key(self):
		self.assertNotIn("PRIVATE KEY", self.raw, "a key in the samples ships to every site and to GitHub")

	def test_certificate_and_key_fields_stay_blank(self):
		for idx, invoice in enumerate(self.invoices):
			for field in FILLED_AT_RUN_TIME:
				self.assertFalse(invoice.get(field), f"invoice {idx}: {field} is filled by demo.get_public_info")

	def test_seller_stays_blank(self):
		for idx, invoice in enumerate(self.invoices):
			seller = invoice.get("company") or {}
			self.assertFalse(any(seller.values()), f"invoice {idx}: the seller is filled by demo.get_company_info")
