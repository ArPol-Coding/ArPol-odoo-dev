# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestGeoipCountrySwitcher(HttpCase):
    def test_anonymous_cannot_override_country(self):
        with self.assertRaises(Exception):
            self.make_jsonrpc_request(
                "/website_geoip_country_switcher/set",
                {"country_code": "FR"},
            )

    def test_internal_user_can_force_france_switzerland_and_reset(self):
        self.authenticate("admin", "admin")

        state = self.make_jsonrpc_request("/website_geoip_country_switcher/state")
        self.assertFalse(state["override"])
        self.assertFalse(state["country_code"])
        self.assertNotEqual(state["proxy"], "GeoipCountryProxy")

        self.make_jsonrpc_request(
            "/website_geoip_country_switcher/set",
            {"country_code": "fr"},
        )
        state = self.make_jsonrpc_request("/website_geoip_country_switcher/state")
        self.assertEqual(state["override"], "FR")
        self.assertEqual(state["country_code"], "FR")
        self.assertEqual(state["raw_country_code"], "FR")
        self.assertEqual(state["raw_get_country_code"], "FR")

        self.make_jsonrpc_request(
            "/website_geoip_country_switcher/set",
            {"country_code": "CH"},
        )
        state = self.make_jsonrpc_request("/website_geoip_country_switcher/state")
        self.assertEqual(state["override"], "CH")
        self.assertEqual(state["country_code"], "CH")
        self.assertEqual(state["raw_country_code"], "CH")
        self.assertEqual(state["raw_country_name"], "Switzerland")
        self.assertEqual(state["raw_get_country"], "Switzerland")
        self.assertEqual(state["raw_get_country_code"], "CH")
        self.assertEqual(state["proxy"], "GeoipCountryProxy")
        self.assertEqual(state["frontend_country"], "CH")

        self.make_jsonrpc_request(
            "/website_geoip_country_switcher/set",
            {"country_code": ""},
        )
        state = self.make_jsonrpc_request("/website_geoip_country_switcher/state")
        self.assertFalse(state["override"])
        self.assertFalse(state["country_code"])
        self.assertNotEqual(state["proxy"], "GeoipCountryProxy")
        self.assertFalse(state["frontend_country"])

    def test_unknown_country_is_rejected(self):
        self.authenticate("admin", "admin")
        with self.assertRaises(Exception):
            self.make_jsonrpc_request(
                "/website_geoip_country_switcher/set",
                {"country_code": "ZZ"},
            )
