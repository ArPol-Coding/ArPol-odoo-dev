# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import AccessError
from odoo.tests.common import new_test_user

from .common import DashboardHtmlCommon


class TestHtmlContent(DashboardHtmlCommon):
    def test_empty_by_default(self):
        dashboard = self.create_dashboard()
        self.assertFalse(dashboard.html_content)
        self.assertFalse(dashboard.has_html_content)

    def test_blank_page_counts_as_empty(self):
        dashboard = self.create_dashboard(html_content="  \n ")
        self.assertFalse(dashboard.has_html_content)

    def test_filled_page(self):
        dashboard = self.create_dashboard(html_content='<b data-cell="total"></b>')
        self.assertTrue(dashboard.has_html_content)

    def test_reader_sees_page_but_cannot_write_it(self):
        dashboard = self.create_dashboard(html_content="<p>page</p>")
        as_reader = dashboard.with_user(self.reader)
        self.assertEqual(as_reader.html_content, "<p>page</p>")
        with self.assertRaises(AccessError):
            as_reader.write({"html_content": "<p>other</p>"})

    def test_manager_writes_page(self):
        dashboard = self.create_dashboard()
        dashboard.with_user(self.manager).write({"html_content": "<p>new</p>"})
        self.assertEqual(dashboard.html_content, "<p>new</p>")

    def test_user_outside_the_groups_sees_nothing(self):
        dashboard = self.create_dashboard(html_content="<p>page</p>")
        outsider = new_test_user(self.env, login="html_outsider")
        self.assertFalse(
            self.env["spreadsheet.dashboard"]
            .with_user(outsider)
            .search([("id", "=", dashboard.id)])
        )

    def test_edit_views_load(self):
        for view in ("list", "form"):
            self.env["spreadsheet.dashboard"].get_view(
                self.env.ref(f"spreadsheet_dashboard_html.view_dashboard_html_{view}").id
            )
