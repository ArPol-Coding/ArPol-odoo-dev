# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user


class DashboardHtmlCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env["res.groups"].create({"name": "html dashboard test group"})
        cls.reader = new_test_user(cls.env, login="html_reader")
        cls.reader.groups_id |= cls.group
        cls.manager = new_test_user(
            cls.env, login="html_manager", groups="spreadsheet_dashboard.group_dashboard_manager"
        )
        cls.manager.groups_id |= cls.group

    def create_dashboard(self, **vals):
        dashboard_group = self.env["spreadsheet.dashboard.group"].create({"name": "html group"})
        return self.env["spreadsheet.dashboard"].create(
            {
                "name": "html dashboard",
                "group_ids": [Command.set(self.group.ids)],
                "dashboard_group_id": dashboard_group.id,
                **vals,
            }
        )
