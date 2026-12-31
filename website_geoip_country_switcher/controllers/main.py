# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from odoo.addons.website_geoip_country_switcher.models.website import SESSION_COUNTRY_KEY


class GeoipCountrySwitcher(http.Controller):
    def _require_internal_user(self):
        if not request.env.user.has_group("base.group_user"):
            raise AccessError("Only internal users can change the test country.")

    def _state(self):
        geoip = request.geoip
        return {
            "country_code": request.website._get_geoip_country_code(),
            "raw_country_code": geoip.country_code,
            "raw_country_name": geoip.country_name,
            "raw_get_country": geoip.get("country"),
            "raw_get_country_code": geoip.get("country_code"),
            "proxy": geoip.__class__.__name__,
            "frontend_country": request.env["ir.http"].get_frontend_session_info().get(
                "geoip_country_code"
            ),
            "override": request.session.get(SESSION_COUNTRY_KEY) or False,
            "debug": bool(request.session.debug),
        }

    @http.route(
        "/website_geoip_country_switcher/state",
        type="json",
        auth="public",
        website=True,
        readonly=True,
    )
    def country_switcher_state(self):
        return self._state()

    @http.route(
        "/website_geoip_country_switcher/set",
        type="json",
        auth="public",
        website=True,
    )
    def country_switcher_set(self, country_code=None):
        self._require_internal_user()
        code = (country_code or "").strip().upper()
        if code:
            country = request.env["res.country"].sudo().search([("code", "=", code)], limit=1)
            if not country:
                raise UserError("Unknown country code.")
            request.session[SESSION_COUNTRY_KEY] = code
        else:
            request.session.pop(SESSION_COUNTRY_KEY, None)
        return self._state()
