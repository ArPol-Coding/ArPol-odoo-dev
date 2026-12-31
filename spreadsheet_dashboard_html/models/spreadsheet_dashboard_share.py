# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class SpreadsheetDashboardShare(models.Model):
    _inherit = "spreadsheet.dashboard.share"

    html_content = fields.Text(
        string="HTML Page",
        readonly=True,
        help="Copy of the HTML page of the dashboard, frozen when the link is created.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        # La copie vient toujours du tableau de bord, jamais du client : l'appel RPC
        # de partage transmet ses valeurs telles quelles.
        for vals in vals_list:
            vals["html_content"] = self._get_dashboard_html_content(vals.get("dashboard_id"))
        return super().create(vals_list)

    @api.model
    def _get_dashboard_html_content(self, dashboard_id):
        dashboard = self.env["spreadsheet.dashboard"].browse(dashboard_id).exists()
        return dashboard.html_content or False
