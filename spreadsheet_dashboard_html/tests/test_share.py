# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests.common import HttpCase
from odoo.tools import mute_logger

from .common import DashboardHtmlCommon


class TestShareHtml(DashboardHtmlCommon, HttpCase):
    def share(self, dashboard, **extra):
        return self.env["spreadsheet.dashboard.share"].create(
            {
                "dashboard_id": dashboard.id,
                "spreadsheet_data": dashboard.spreadsheet_data,
                **extra,
            }
        )

    def test_share_freezes_the_page(self):
        dashboard = self.create_dashboard(html_content="<p>v1</p>")
        share = self.share(dashboard)
        dashboard.html_content = "<p>v2</p>"
        self.assertEqual(share.html_content, "<p>v1</p>")

    def test_client_cannot_choose_the_shared_page(self):
        dashboard = self.create_dashboard(html_content="<p>real</p>")
        share = self.share(dashboard, html_content="<p>forged</p>")
        self.assertEqual(share.html_content, "<p>real</p>")

    def test_share_without_page(self):
        share = self.share(self.create_dashboard())
        self.assertFalse(share.html_content)

    def test_share_url_rpc(self):
        dashboard = self.create_dashboard(html_content="<p>rpc</p>")
        url = self.env["spreadsheet.dashboard.share"].action_get_share_url(
            {"dashboard_id": dashboard.id, "spreadsheet_data": dashboard.spreadsheet_data}
        )
        share = self.env["spreadsheet.dashboard.share"].search(
            [("dashboard_id", "=", dashboard.id)]
        )
        self.assertEqual(url, share.full_url)
        self.assertEqual(share.html_content, "<p>rpc</p>")

    def test_public_html_route(self):
        share = self.share(self.create_dashboard(html_content="<p>public</p>"))
        response = self.url_open(f"/dashboard/html/{share.id}/{share.access_token}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"html": "<p>public</p>"})

    def test_public_html_route_wrong_token(self):
        share = self.share(self.create_dashboard(html_content="<p>public</p>"))
        with mute_logger("odoo.http"):
            response = self.url_open(f"/dashboard/html/{share.id}/not-the-token")
        self.assertEqual(response.status_code, 403)

    def test_public_html_route_unknown_share(self):
        with mute_logger("odoo.http"):
            response = self.url_open("/dashboard/html/999999/token")
        self.assertEqual(response.status_code, 404)

    def test_portal_announces_the_page_url(self):
        share = self.share(self.create_dashboard(html_content="<p>public</p>"))
        response = self.url_open(f"/dashboard/share/{share.id}/{share.access_token}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"/dashboard/html/{share.id}/{share.access_token}", response.text)

    def test_portal_without_page_has_no_url(self):
        share = self.share(self.create_dashboard())
        response = self.url_open(f"/dashboard/share/{share.id}/{share.access_token}")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("htmlUrl", response.text)
