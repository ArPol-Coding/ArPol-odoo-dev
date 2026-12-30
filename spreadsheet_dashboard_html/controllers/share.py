# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import http
from odoo.http import request

from odoo.addons.spreadsheet_dashboard.controllers.share import DashboardShareRoute


class DashboardHtmlShareRoute(DashboardShareRoute):
    @http.route()
    def share_portal(self, share_id=None, token=None):
        response = super().share_portal(share_id=share_id, token=token)
        share = request.env["spreadsheet.dashboard.share"].sudo().browse(share_id)
        if share.html_content:
            response.qcontext["props"]["htmlUrl"] = f"/dashboard/html/{share.id}/{token}"
        return response

    @http.route(
        ["/dashboard/html/<int:share_id>/<token>"],
        type="http",
        auth="public",
        methods=["GET"],
    )
    def get_shared_dashboard_html(self, share_id, token):
        share = request.env["spreadsheet.dashboard.share"].sudo().browse(share_id).exists()
        if not share:
            raise request.not_found()
        share._check_dashboard_access(token)
        return request.make_json_response({"html": share.html_content or ""})
