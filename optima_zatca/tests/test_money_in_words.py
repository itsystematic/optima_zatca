"""custom_money_in_words reads the fraction length through NumberFormat now that Frappe 16 deprecates
get_number_format_info; the words it writes on every save must not change by a byte."""

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from optima_zatca import money_in_words

# Written by the get_number_format_info version (v4.1.3) for SAR, "#,###.##", fraction Halala.
SAR_WORDS = {
	0: "SAR Zero  only .",
	0.5: "Fifty  Halala  only .",
	0.01: "One  Halala  only .",
	1: "One  SAR  only .",
	15.75: "Fifteen  SAR and  Seventy Five  Halala  only .",
	100: "One Hundred  SAR  only .",
	1234.5: "One Thousand, Two Hundred And Thirty Four  SAR and  Fifty  Halala  only .",
	1000000: "One Million  SAR  only .",
}


class TestMoneyInWords(UnitTestCase):
	def setUp(self):
		self._lang = frappe.local.lang
		frappe.local.lang = "en"

	def tearDown(self):
		frappe.local.lang = self._lang

	def test_sar_amounts_are_unchanged(self):
		# Catches any change in the words saved on invoices, orders and payments.
		with patch.object(money_in_words.frappe.db, "get_value", return_value="#,###.##"):
			for amount, words in SAR_WORDS.items():
				with self.subTest(amount=amount):
					self.assertEqual(money_in_words.custom_money_in_words(amount, "SAR", "Halala"), words)

	def test_fraction_length_matches_the_deprecated_helper(self):
		# Catches an unknown format raising instead of falling back to 2 digits, as the old helper did.
		self.assertEqual(money_in_words._fraction_length("#,###.##"), 2)
		self.assertEqual(money_in_words._fraction_length("#,###.###"), 3)
		self.assertEqual(money_in_words._fraction_length("#,###"), 0)
		self.assertEqual(money_in_words._fraction_length("not a format"), 2)
