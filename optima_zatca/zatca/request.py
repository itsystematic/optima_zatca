"""Send HTTP requests to ZATCA.

The URL comes from the Optima Zatca Setting's environment and an endpoint name; the headers and
body come from the caller in zatca/api.py. Nothing here reads a response: whatever ZATCA returns
goes back to the caller to judge.
"""

import requests
import frappe
from frappe import _


# ====================================================================================================
# ENDPOINTS
# One URL per endpoint for each environment a setting's api_endpoints field can name.
# "complainace_checks" is misspelt, but the same key is stored on Optima Zatca Logs and filtered on by
# the Zatca Logs report, so renaming it means migrating those rows as well.


BASEURL = {
    "sandbox" : {
        "compliance": "https://gw-fatoora.zatca.gov.sa/e-invoicing/developer-portal/compliance",
        "complainace_checks": "https://gw-fatoora.zatca.gov.sa/e-invoicing/developer-portal/compliance/invoices",
        "onboarding": "https://gw-fatoora.zatca.gov.sa/e-invoicing/developer-portal/production/csids",
        "clearance": "https://gw-fatoora.zatca.gov.sa/e-invoicing/developer-portal/invoices/clearance/single",
        "reporting": "https://gw-fatoora.zatca.gov.sa/e-invoicing/developer-portal/invoices/reporting/single",
    },
    "simulation" : {
        "compliance": "https://gw-fatoora.zatca.gov.sa/e-invoicing/simulation/compliance",
        "complainace_checks": "https://gw-fatoora.zatca.gov.sa/e-invoicing/simulation/compliance/invoices",
        "onboarding": "https://gw-fatoora.zatca.gov.sa/e-invoicing/simulation/production/csids",
        "clearance": "https://gw-fatoora.zatca.gov.sa/e-invoicing/simulation/invoices/clearance/single",
        "reporting": "https://gw-fatoora.zatca.gov.sa/e-invoicing/simulation/invoices/reporting/single",
    } ,
    "production" : {
        "compliance": "https://gw-fatoora.zatca.gov.sa/e-invoicing/core/compliance",
        "complainace_checks": "https://gw-fatoora.zatca.gov.sa/e-invoicing/core/compliance/invoices",
        "onboarding": "https://gw-fatoora.zatca.gov.sa/e-invoicing/core/production/csids",
        "clearance": "https://gw-fatoora.zatca.gov.sa/e-invoicing/core/invoices/clearance/single",
        "reporting": "https://gw-fatoora.zatca.gov.sa/e-invoicing/core/invoices/reporting/single",
    }
}


def get_base_url(setting=None , endpoint:str=None) -> str :
    """The URL of `endpoint` in the environment the Optima Zatca Setting points at.

    `setting` may be the setting's name or the loaded document: the submission workflow and
    demo.py pass the document, and Frappe 16 refuses a document as a get_value filter.
    """
    if not setting :
        frappe.throw(_("Please Select Company"))

    if isinstance(setting, str):
        environment = frappe.db.get_value("Optima Zatca Setting" , setting , "api_endpoints")
    else:
        environment = setting.get("api_endpoints")

    return BASEURL.get(environment).get(endpoint)


# ====================================================================================================
# REQUESTS
# Every call has a timeout: without one a ZATCA outage holds the web worker until the server's own
# limit kills it, with nothing logged. A timeout or a network failure is logged in the Error Log and
# thrown as a readable message, the same for POST, GET and PATCH.


# (connect, read) in seconds. The read limit is long because clearance can take a while at ZATCA.
ZATCA_TIMEOUT = (10, 60)


def _block_in_tests():
    """No test may reach ZATCA in any environment: the invoice it sends is fabricated, but the
    certificate it is signed with is the site's real one."""
    if frappe.flags.in_test:
        frappe.throw(_("ZATCA requests are blocked while tests run."))


def _send(method: str, setting, endpoint: str, header: dict, json_data):
    url = get_base_url(setting, endpoint)
    try:
        return getattr(requests, method)(url, headers=header, json=json_data, timeout=ZATCA_TIMEOUT)
    except requests.Timeout:
        frappe.log_error(title=f"ZATCA {endpoint} request timed out", message=frappe.get_traceback())
        frappe.throw(
            _("ZATCA did not respond within {0} seconds. Please try again later.").format(sum(ZATCA_TIMEOUT)),
            title=_("ZATCA Timeout"),
        )
    except Exception:
        frappe.log_error(title=f"ZATCA {endpoint} request failed", message=frappe.get_traceback())
        frappe.throw(_("Zatca Is Not Responding Please Try Again Later"))


def make_post_request(setting, endpoint, header, json_data):
    _block_in_tests()
    return _send("post", setting, endpoint, header, json_data)


def make_get_request(setting , endpoint , header ,json_data) :
    _block_in_tests()
    return _send("get", setting, endpoint, header, json_data)


def make_patch_request(setting , endpoint , header , json_data) :
    # The parameter is `header`, as api.renew_production_csid passes it; it was `headers`, and the
    # call reached requests.patch as `header=`, so every certificate renewal raised TypeError.
    _block_in_tests()
    return _send("patch", setting, endpoint, header, json_data)
