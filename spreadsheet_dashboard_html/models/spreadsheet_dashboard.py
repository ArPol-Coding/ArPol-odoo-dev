# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class SpreadsheetDashboard(models.Model):
    _inherit = "spreadsheet.dashboard"

    html_content = fields.Text(
        string="HTML Page",
        help="When filled, this page replaces the spreadsheet display of the dashboard. "
        "Values come from the spreadsheet through data-cell attributes.",
    )
    has_html_content = fields.Boolean(
        string="HTML Page Set",
        compute="_compute_has_html_content",
    )

    @api.depends("html_content")
    def _compute_has_html_content(self):
        for dashboard in self:
            dashboard.has_html_content = bool((dashboard.html_content or "").strip())
