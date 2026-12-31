# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import copy
import json
from unittest.mock import patch

from odoo.addons.mcp_server.controllers import utils
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..tools import html_page, spreadsheet_state

SPREADSHEET = {
    "version": 21,
    "odooVersion": 12,
    "sheets": [
        {
            "id": "calc",
            "name": "Calculations",
            "cells": {"B1": {"content": '=PIVOT.VALUE(1,"__count")'}},
        },
        {
            "id": "partners",
            "name": "_HTML_partners",
            "cells": {"A1": {"content": "=PIVOT(1)"}},
        },
        {
            "id": "html",
            "name": "_HTML",
            "cells": {
                "A1": {"content": "nb_contacts"},
                "B1": {"content": "=Calculations!B1"},
            },
        },
    ],
    "pivots": {
        "1": {
            "type": "ODOO",
            "formulaId": "1",
            "name": "Contacts",
            "model": "res.partner",
            "domain": [],
            "context": {},
            "rows": [{"fieldName": "country_id"}],
            "columns": [],
            "measures": [{"id": "__count", "fieldName": "__count"}],
        }
    },
    "pivotNextId": 2,
}
PAGE = (
    "<html><body><h1>Contacts</h1><p data-cell='nb_contacts'></p>"
    "<table data-range='partners' data-range-header></table></body></html>"
)


@tagged("post_install", "-at_install")
class TestDashboardTools(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_group = cls.env.ref("base.group_user")
        cls.team = cls.env["res.groups"].create({"name": "Test team"})
        cls.admin = new_test_user(
            cls.env,
            "dash_admin",
            "base.group_user,spreadsheet_dashboard.group_dashboard_manager",
        )
        cls.user = new_test_user(cls.env, "dash_user", "base.group_user")
        cls.section = cls.env["spreadsheet.dashboard.group"].create({"name": "Test"})
        config = cls.env["mcp.enabled.model"].search([("model_name", "=", "spreadsheet.dashboard")])
        config.unlink()
        cls.config = cls.env["mcp.enabled.model"].create(
            {
                "model_id": cls.env["ir.model"]._get_id("spreadsheet.dashboard"),
                "allow_read": True,
                "allow_create": True,
                "allow_write": True,
                "allow_unlink": False,
                "allow_method_calls": False,
            }
        )
        # Hors requête HTTP, l'interrupteur général du serveur MCP répond « coupé ».
        patcher = patch.object(utils, "is_mcp_enabled", return_value=True)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        cls.has_revisions = "current_revision_uuid" in cls.env["spreadsheet.dashboard"]._fields

    def tools(self, user):
        return self.env["mcp.mixin"].with_user(user)

    def create(self, user=None, **kwargs):
        values = {
            "name": "Contacts",
            "section_id": self.section.id,
            "group_ids": [self.user_group.id],
            "spreadsheet": copy.deepcopy(SPREADSHEET),
            "html_content": PAGE,
        }
        values.update(kwargs)
        result = self.tools(user or self.admin).dashboard_create(**values)
        return result["structuredContent"]

    # -- création --------------------------------------------------------
    def test_create(self):
        result = self.create()
        dashboard = self.env["spreadsheet.dashboard"].browse(result["id"])
        self.assertFalse(dashboard.is_published)
        self.assertEqual(dashboard.group_ids, self.user_group)
        self.assertEqual(dashboard.create_uid, self.admin)
        self.assertEqual(dashboard.html_content, PAGE)
        self.assertTrue(result["has_html_content"])
        self.assertIn("/odoo/dashboards?dashboard_id=%s" % dashboard.id, result["dashboard_url"])

    def test_create_without_page(self):
        data = copy.deepcopy(SPREADSHEET)
        data["sheets"] = data["sheets"][:1]
        result = self.create(html_content=None, spreadsheet=data)
        self.assertFalse(result["has_html_content"])

    def test_create_json_text(self):
        result = self.create(
            spreadsheet=json.dumps(SPREADSHEET), group_ids=str([self.user_group.id])
        )
        self.assertTrue(result["id"])

    def test_create_refused_without_role(self):
        with self.assertRaisesRegex(AccessError, "Admin role"):
            self.create(user=self.user)

    def test_create_refused_by_mcp_config(self):
        self.config.allow_create = False
        with self.assertRaisesRegex(AccessError, "via MCP"):
            self.create()

    def test_create_requires_own_group(self):
        with self.assertRaisesRegex(UserError, "belongs to none"):
            self.create(group_ids=[self.team.id])
        with self.assertRaises(UserError):
            self.create(group_ids=[])

    def test_create_checks_spreadsheet(self):
        data = copy.deepcopy(SPREADSHEET)
        data["pivots"]["1"]["rows"] = [{"fieldName": "not_a_field"}]
        with self.assertRaisesRegex(UserError, "not_a_field"):
            self.create(spreadsheet=data)
        data = copy.deepcopy(SPREADSHEET)
        data["pivots"]["1"]["sortedColumn"] = {
            "groupId": [[], []],
            "measure": "__count:sum",
            "order": "desc",
        }
        with self.assertRaisesRegex(UserError, "sortedColumn"):
            self.create(spreadsheet=data)
        with self.assertRaisesRegex(UserError, "sheets"):
            self.create(spreadsheet={"sheets": []})

    def test_create_checks_page_against_the_spreadsheet(self):
        with self.assertRaisesRegex(UserError, "unknown_name"):
            self.create(html_content=PAGE.replace("nb_contacts", "unknown_name"))
        with self.assertRaisesRegex(UserError, "_HTML_missing"):
            self.create(html_content=PAGE.replace("partners", "missing"))
        data = copy.deepcopy(SPREADSHEET)
        data["sheets"].pop()
        with self.assertRaisesRegex(UserError, "no '_HTML' sheet"):
            self.create(spreadsheet=data)

    def test_create_checks_mapping_sheet(self):
        data = copy.deepcopy(SPREADSHEET)
        data["sheets"][2]["cells"]["B1"] = {"content": "42"}
        with self.assertRaisesRegex(UserError, "must be a formula"):
            self.create(spreadsheet=data)
        data = copy.deepcopy(SPREADSHEET)
        data["sheets"][2]["cells"]["A2"] = {"content": "Bad Name"}
        data["sheets"][2]["cells"]["B2"] = {"content": "=Calculations!B1"}
        with self.assertRaisesRegex(UserError, "lowercase"):
            self.create(spreadsheet=data)

    def test_create_refuses_unsafe_page(self):
        with self.assertRaisesRegex(UserError, "script"):
            self.create(html_content=PAGE.replace("<h1>", "<script>1</script><h1>"))

    # -- lecture ---------------------------------------------------------
    def test_read_rights(self):
        dashboard_id = self.create()["id"]
        read = self.tools(self.user).dashboard_read(dashboard_id)["structuredContent"]
        self.assertFalse(read["can_write"])
        self.assertEqual(read["html_content"], PAGE)
        self.assertEqual(len(read["spreadsheet"]["sheets"]), 3)
        light = self.tools(self.user).dashboard_read(dashboard_id, include_spreadsheet=False)
        self.assertNotIn("spreadsheet", light["structuredContent"])

    def test_hidden_outside_groups(self):
        """La page suit les groupes du tableau, y compris pour un administrateur."""
        self.admin.groups_id |= self.team
        dashboard_id = self.create(group_ids=[self.team.id])["id"]
        other = new_test_user(
            self.env,
            "dash_admin2",
            "base.group_user,spreadsheet_dashboard.group_dashboard_manager",
        )
        for user in (self.user, other):
            with self.assertRaises(AccessError):
                self.tools(user).dashboard_read(dashboard_id)

    # -- modification ----------------------------------------------------
    def test_update_values(self):
        dashboard_id = self.create()["id"]
        result = self.tools(self.admin).dashboard_update(
            dashboard_id, name="Other", is_published=True, html_content=""
        )["structuredContent"]
        self.assertEqual(result["name"], "Other")
        self.assertTrue(result["is_published"])
        self.assertFalse(result["has_html_content"])

    def test_update_page_is_checked(self):
        dashboard_id = self.create()["id"]
        tools = self.tools(self.admin)
        with self.assertRaisesRegex(UserError, "unknown_name"):
            tools.dashboard_update(
                dashboard_id, html_content=PAGE.replace("nb_contacts", "unknown_name")
            )
        with self.assertRaisesRegex(UserError, "script"):
            tools.dashboard_update(dashboard_id, html_content="<script>1</script>")
        new_page = PAGE.replace("<h1>Contacts</h1>", "<h1>Partners</h1>")
        tools.dashboard_update(dashboard_id, html_content=new_page)
        self.assertEqual(
            self.env["spreadsheet.dashboard"].browse(dashboard_id).html_content, new_page
        )

    def test_update_refused(self):
        dashboard_id = self.create()["id"]
        with self.assertRaisesRegex(AccessError, "Admin role"):
            self.tools(self.user).dashboard_update(dashboard_id, name="No")
        self.config.allow_write = False
        with self.assertRaisesRegex(AccessError, "via MCP"):
            self.tools(self.admin).dashboard_update(dashboard_id, name="No")

    def test_update_nothing(self):
        dashboard_id = self.create()["id"]
        with self.assertRaisesRegex(UserError, "Nothing to change"):
            self.tools(self.admin).dashboard_update(dashboard_id)

    def test_update_commands_keep_history(self):
        if not self.has_revisions:
            self.skipTest("Enterprise spreadsheet edition not installed")
        created = self.create()
        tools = self.tools(self.admin)
        command = {
            "type": "UPDATE_CELL",
            "sheetId": "calc",
            "col": 0,
            "row": 0,
            "content": "Count",
        }
        first = tools.dashboard_update(
            created["id"], commands=[command], revision_id=created["revision_id"]
        )["structuredContent"]
        self.assertNotEqual(first["revision_id"], created["revision_id"])
        # Une seconde écriture sur l'ancienne version est refusée.
        with self.assertRaisesRegex(UserError, "changed since"):
            tools.dashboard_update(
                created["id"], commands=[command], revision_id=created["revision_id"]
            )
        with self.assertRaisesRegex(UserError, "changed since"):
            tools.dashboard_update(created["id"], commands=[command])
        read = tools.dashboard_read(created["id"])["structuredContent"]
        self.assertEqual(read["revisions"][0]["commands"], [command])
        self.assertEqual(read["revision_id"], first["revision_id"])

    def test_commands_that_would_break_the_page_are_refused(self):
        if not self.has_revisions:
            self.skipTest("Enterprise spreadsheet edition not installed")
        created = self.create()
        tools = self.tools(self.admin)
        with self.assertRaisesRegex(UserError, "_HTML_partners"):
            tools.dashboard_update(
                created["id"],
                commands=[{"type": "DELETE_SHEET", "sheetId": "partners"}],
                revision_id=created["revision_id"],
            )
        with self.assertRaisesRegex(UserError, "nb_contacts"):
            tools.dashboard_update(
                created["id"],
                commands=[{"type": "CLEAR_CELL", "sheetId": "html", "col": 0, "row": 0}],
                revision_id=created["revision_id"],
            )
        # Le même changement est accepté avec une page qui n'en dépend plus.
        page = "<p data-range='partners'></p>"
        tools.dashboard_update(
            created["id"],
            html_content=page,
            commands=[{"type": "CLEAR_CELL", "sheetId": "html", "col": 0, "row": 0}],
            revision_id=created["revision_id"],
        )

    def test_commands_need_the_enterprise_edition(self):
        created = self.create()
        with patch.object(
            type(self.env["mcp.mixin"]), "_dashboard_has_revisions", return_value=False
        ):
            with self.assertRaisesRegex(UserError, "Enterprise"):
                self.tools(self.admin).dashboard_update(
                    created["id"],
                    commands=[{"type": "CLEAR_CELL", "sheetId": "calc", "col": 0, "row": 0}],
                    revision_id="x",
                )

    def test_no_delete_nor_share_tool(self):
        names = [n for n in self.env["mcp.mixin"]._get_mcp_tools() if "dashboard" in n]
        self.assertEqual(sorted(names), ["dashboard_create", "dashboard_read", "dashboard_update"])

    # -- outils de contrôle ----------------------------------------------
    def test_page_issues(self):
        self.assertEqual(html_page.issues(PAGE), [])
        for bad in (
            "<script>1</script>",
            "<p onclick='x()'>a</p>",
            "<img src='https://example.com/a.png'>",
            "<a href='https://example.com'>a</a>",
            "<select></select>",
            "<style>@import 'https://example.com/a.css';</style>",
            "<p style='background:url(//example.com/a.png)'>a</p>",
            "<strong data-cell='total'>1 200</strong>",
            "<strong data-cell='Bad Name'></strong>",
            "<table data-range='Bad-Name'></table>",
            "<meta http-equiv='refresh' content='0'>",
            "<object data='x'></object>",
        ):
            self.assertTrue(html_page.issues("<body>%s</body>" % bad), bad)
        ok = (
            "<style>p{color:red}</style><img src='data:image/png;base64,AA=='>"
            "<a href='#top'>top</a><svg><rect width='3' height='3'/></svg>"
            "<i data-cell='total' style='height: calc(var(--cell-value) * 1%)'></i>"
        )
        self.assertEqual(html_page.issues(ok), [])

    def test_placeholders(self):
        self.assertEqual(html_page.placeholders(PAGE), ({"nb_contacts"}, {"partners"}))

    def test_commands_checks(self):
        state = spreadsheet_state.SpreadsheetState(SPREADSHEET)
        cell = {"type": "UPDATE_CELL", "sheetId": "new", "col": 0, "row": 0}
        create = {
            "type": "CREATE_SHEET",
            "sheetId": "new",
            "name": "New",
            "position": 3,
        }
        for bad in (
            [cell],
            [dict(cell, sheetId="calc", col=26)],
            [dict(cell, sheetId="calc", row="0")],
            [{"type": "UPDATE_LOCALE"}],
            [{"type": "UPDATE_ODOO_PIVOT_DOMAIN", "pivotId": "9", "domain": []}],
            [dict(create, name="calculations")],
            [{"type": "REMOVE_GLOBAL_FILTER", "id": "x"}],
            [{"type": "DELETE_FIGURE", "sheetId": "calc", "id": "x"}],
        ):
            with self.assertRaises(spreadsheet_state.SpreadsheetError):
                copy.deepcopy(state).check_and_apply(bad)
        state.check_and_apply([create, cell])

    def test_state_follows_cells_and_sheets(self):
        state = spreadsheet_state.SpreadsheetState(SPREADSHEET)
        self.assertEqual(state.mapping()[0], {"nb_contacts": "=Calculations!B1"})
        self.assertEqual(state.range_names(), {"partners"})
        state.check_and_apply(
            [
                {"type": "UPDATE_CELL", "sheetId": "html", "col": 0, "row": 1, "content": "second"},
                {"type": "UPDATE_CELL", "sheetId": "html", "col": 1, "row": 1, "content": "=1+1"},
                {"type": "RENAME_SHEET", "sheetId": "partners", "name": "_HTML_other"},
            ]
        )
        self.assertEqual(set(state.mapping()[0]), {"nb_contacts", "second"})
        self.assertEqual(state.range_names(), {"other"})

    def test_undone_revisions_ignored(self):
        create = {"type": "CREATE_SHEET", "sheetId": "x", "name": "X", "position": 1}
        revisions = [
            {"type": "REMOTE_REVISION", "nextRevisionId": "r1", "commands": [create]},
            {
                "type": "REVISION_UNDONE",
                "nextRevisionId": "r2",
                "undoneRevisionId": "r1",
            },
        ]
        self.assertNotIn("x", spreadsheet_state.SpreadsheetState(SPREADSHEET, revisions).sheets)
