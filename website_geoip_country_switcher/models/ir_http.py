# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models
from odoo.http import request

from .geoip_proxy import GeoipCountryProxy
from .website import SESSION_COUNTRY_KEY


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _apply_geoip_country_proxy(cls):
        """Replace request.geoip for the current request when a developer country is set."""
        if not request or not request.session.get(SESSION_COUNTRY_KEY):
            return
        user = request.env.user
        if not user or not user.has_group("base.group_user"):
            return
        if isinstance(request.geoip, GeoipCountryProxy):
            return
        code = request.session[SESSION_COUNTRY_KEY]
        country = request.env["res.country"].sudo().search([("code", "=", code)], limit=1)
        name = country.name if country else code
        request.geoip = GeoipCountryProxy(request.geoip, code, name)

    @classmethod
    def _dispatch(cls, endpoint):
        # Controller routes are dispatched here.
        cls._apply_geoip_country_proxy()
        return super()._dispatch(endpoint)

    @classmethod
    def _serve_fallback(cls):
        # Website pages that do not match a controller route are rendered by
        # the fallback path, without going through _dispatch.
        cls._apply_geoip_country_proxy()
        return super()._serve_fallback()
