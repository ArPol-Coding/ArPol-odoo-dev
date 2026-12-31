# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models
from odoo.http import request

SESSION_COUNTRY_KEY = "geoip_country_override"


class Website(models.Model):
    _inherit = "website"

    def _get_geoip_country_code(self):
        """Developer session override for country-specific pricelist tests.

        Only internal users can set the session key. ``request.geoip`` itself is
        intentionally left unchanged, so visitor statistics, form defaults,
        live chat and delivery lookups keep using the real request data.
        """
        country_code = super()._get_geoip_country_code()
        session = request.session if request else None
        if (
            self.env.user.has_group("base.group_user")
            and session is not None
            and SESSION_COUNTRY_KEY in session
        ):
            country_code = session[SESSION_COUNTRY_KEY] or country_code
        return country_code
