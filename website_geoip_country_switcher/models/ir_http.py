# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models
from odoo.http import request

from .geoip_proxy import GeoipCountryProxy
from .website import SESSION_COUNTRY_KEY


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _dispatch(cls, endpoint):
        # Install the session country before any controller, QWeb view or
        # website pre-dispatch code reads request.geoip.
        if request and request.session.get(SESSION_COUNTRY_KEY):
            user = request.env.user
            if user and user.has_group("base.group_user"):
                code = request.session[SESSION_COUNTRY_KEY]
                country = request.env["res.country"].sudo().search(
                    [("code", "=", code)], limit=1
                )
                name = country.name if country else code
                request.geoip = GeoipCountryProxy(request.geoip, code, name)
        return super()._dispatch(endpoint)
