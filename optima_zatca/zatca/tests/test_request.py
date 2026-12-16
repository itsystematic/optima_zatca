"""The transport refuses every ZATCA request while tests run, so no test can send one.

Each sender runs with its requests function patched, so even a broken guard sends nothing.
"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from optima_zatca.zatca import request


class TestRequestsBlockedInTests(FrappeTestCase):
    def test_no_sender_reaches_zatca(self):
        senders = {
            "post": request.make_post_request,
            "get": request.make_get_request,
            "patch": request.make_patch_request,
        }
        for method, send in senders.items():
            with self.subTest(method=method), patch.object(request.requests, method) as http:
                with self.assertRaises(frappe.ValidationError):
                    send("Any Setting", "reporting", {}, {})
                http.assert_not_called()


class TestBaseUrl(FrappeTestCase):
    def test_environment_comes_from_a_setting_name_or_a_loaded_setting(self):
        loaded = frappe.get_doc({"doctype": "Optima Zatca Setting", "api_endpoints": "simulation"})
        with patch.object(request.frappe.db, "get_value", return_value="sandbox") as get_value:
            self.assertEqual(request.get_base_url("Any Setting", "reporting"), request.BASEURL["sandbox"]["reporting"])
            # The sample-invoice and Send to ZATCA paths pass the document itself.
            self.assertEqual(request.get_base_url(loaded, "reporting"), request.BASEURL["simulation"]["reporting"])
            get_value.assert_called_once()


class TestTimeouts(FrappeTestCase):
    """_send is what every sender calls once the test guard has passed; it is called directly here,
    with requests patched, because the guard refuses every request while tests run."""

    def _send(self, method="post", **http):
        with (
            patch.object(request, "get_base_url", return_value="https://zatca.invalid/reporting"),
            patch.object(request.requests, method, **http) as sent,
            patch.object(request.frappe, "log_error") as log_error,
        ):
            try:
                return request._send(method, "Any Setting", "reporting", {"Accept": "x"}, {"invoice": "x"}), sent, log_error
            except frappe.ValidationError as e:
                return e, sent, log_error

    def test_every_method_sends_the_timeout(self):
        # Catches a request without a timeout, which holds the worker for as long as ZATCA hangs.
        for method in ("post", "get", "patch"):
            with self.subTest(method=method):
                _, sent, _ = self._send(method)
                self.assertEqual(sent.call_args.kwargs["timeout"], request.ZATCA_TIMEOUT)
                self.assertEqual(sent.call_args.kwargs["headers"], {"Accept": "x"})

    def test_a_timeout_is_logged_and_thrown(self):
        # Catches a timeout passing silently or reaching the user as a raw requests error.
        for method in ("post", "get", "patch"):
            with self.subTest(method=method):
                result, _, log_error = self._send(method, side_effect=request.requests.Timeout("slow"))
                self.assertIsInstance(result, frappe.ValidationError)
                log_error.assert_called_once()
                self.assertIn("timed out", log_error.call_args.kwargs["title"])

    def test_a_network_failure_is_logged_and_thrown(self):
        result, _, log_error = self._send(side_effect=request.requests.ConnectionError("down"))
        self.assertIsInstance(result, frappe.ValidationError)
        log_error.assert_called_once()

    def test_the_response_comes_back_as_it_is(self):
        # Catches the wrapper judging ZATCA's answer: the callers in api.py do that.
        result, _, log_error = self._send(**{"return_value": "RESPONSE"})
        self.assertEqual(result, "RESPONSE")
        log_error.assert_not_called()

    def test_renewal_passes_its_headers(self):
        # Catches the header/headers mismatch that made every certificate renewal raise TypeError.
        with patch.object(request, "_block_in_tests"), patch.object(request, "_send") as send:
            request.make_patch_request("Any Setting", "onboarding", header={"OTP": "1"}, json_data={})
        self.assertEqual(send.call_args.args, ("patch", "Any Setting", "onboarding", {"OTP": "1"}, {}))
