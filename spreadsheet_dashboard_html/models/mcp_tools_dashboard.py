# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json
import uuid

from odoo import _, api, models
from odoo.addons.mcp_server.models.mcp_mixin import mcp_tool
from odoo.addons.spreadsheet.utils.validate_data import fields_in_spreadsheet
from odoo.exceptions import AccessError, UserError

from ..tools import html_page as page_tools
from ..tools import spreadsheet_state as sheet_tools

MODEL = "spreadsheet.dashboard"

DASHBOARD_ID = {"type": "integer", "description": "Dashboard ID."}
GROUP_IDS = {
    "type": "array",
    "items": {"type": "integer"},
    "description": "IDs (res.groups) of the groups allowed to see the dashboard and its "
    "page. The calling user must belong to at least one of them.",
}
HTML_CONTENT = {
    "type": "string",
    "description": "HTML page of the dashboard, display only. It replaces the spreadsheet "
    "display. Empty placeholders are filled by Odoo: data-cell='name' (value listed in "
    "the _HTML sheet: column A name, column B formula) and data-range='name' (block of "
    "cells: the whole filled area of the sheet _HTML_<name>, rendered as table rows; "
    "add data-range-header to make the first row the header). Numeric values are also "
    "set as the CSS variable --cell-value, to size bars without script. No script, "
    "link, form or external resource. Empty string: no page, native display.",
}


class McpToolsDashboard(models.AbstractModel):
    """Outils de tableaux de bord pour le serveur MCP.

    Tout s'exécute avec le compte appelant, sans ``sudo`` : les droits de l'application
    Tableaux de bord et la configuration MCP du modèle décident. Ni suppression, ni lien
    public.
    """

    _inherit = "mcp.mixin"

    # ------------------------------------------------------------------
    # Contrôles communs
    # ------------------------------------------------------------------
    @api.model
    def _dashboard_check_rights(self, records, operation):
        """Refus explicite : droits Odoo de l'appelant, puis configuration MCP."""
        if not records.has_access(operation):
            raise AccessError(
                _(
                    "Odoo refuses the operation '%(operation)s' on dashboards for user "
                    "'%(user)s'. Creating or editing dashboards requires the Admin role "
                    "of the Dashboards application, and belonging to one of the "
                    "dashboard's groups.",
                    operation=operation,
                    user=self.env.user.name,
                )
            )
        self._check_op(MODEL, operation)

    @api.model
    def _dashboard_browse(self, dashboard_id, operation):
        model_rs = self._resolve_model(MODEL)
        self._check_op(MODEL, "read")
        dashboard = self._browse_record_or_raise(MODEL, model_rs, dashboard_id)
        self._dashboard_check_rights(dashboard, "read")
        if operation != "read":
            self._dashboard_check_rights(dashboard, operation)
        return dashboard

    @api.model
    def _dashboard_json_arg(self, value, name, kind):
        """Les clients envoient parfois un objet ou une liste sous forme de texte."""
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError as err:
                raise UserError(_("'%s' must be valid JSON.", name)) from err
        if not isinstance(value, kind):
            raise UserError(_("'%s' has an invalid type.", name))
        return value

    @api.model
    def _dashboard_raise(self, title, found):
        if found:
            raise UserError("%s\n- %s" % (title, "\n- ".join(found)))

    @api.model
    def _dashboard_check_groups(self, group_ids):
        ids = self._dashboard_json_arg(group_ids, "group_ids", list)
        if not ids or not all(type(item) is int for item in ids):
            raise UserError(_("'group_ids' must be a non-empty list of group IDs."))
        groups = self.env["res.groups"].browse(ids).exists()
        if len(groups) != len(set(ids)):
            raise UserError(_("Some groups of 'group_ids' do not exist."))
        # Règle native : même un administrateur ne voit que les tableaux de ses groupes.
        if not groups & self.env.user.groups_id:
            raise UserError(
                _(
                    "User '%s' belongs to none of these groups and would lose access to "
                    "the dashboard. Add one of the user's groups.",
                    self.env.user.name,
                )
            )
        return groups

    @api.model
    def _dashboard_check_section(self, section_id):
        section = self.env["spreadsheet.dashboard.group"].browse(section_id).exists()
        if type(section_id) is not int or not section:
            raise UserError(_("Unknown section: use the ID of a 'spreadsheet.dashboard.group'."))
        return section

    @api.model
    def _dashboard_check_page(self, html_content):
        if not isinstance(html_content, str):
            raise UserError(_("'html_content' must be a string."))
        if html_content.strip():
            self._dashboard_raise(_("The HTML page is refused:"), page_tools.issues(html_content))
        return html_content.strip() and html_content

    @api.model
    def _dashboard_check_fields(self, data):
        """Modèles et champs inconnus : le tableur s'ouvrirait avec des erreurs."""
        try:
            by_model = fields_in_spreadsheet(data)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as err:
            raise UserError(
                _("Invalid definition of a pivot, list, chart or filter: %s", repr(err))
            ) from err
        found = []
        for pivot in data["pivots"].values():
            found += sheet_tools.pivot_issues(pivot)
        for model, chains in by_model.items():
            if model not in self.env:
                found.append(_("Unknown model '%s'.", model))
                continue
            for chain in chains:
                current = self.env[model]
                for name in chain.split(":")[0].split("."):
                    field = current._fields.get(name) if current is not None else None
                    if not field:
                        found.append(
                            _("Unknown field '%(field)s' on '%(model)s'.", field=chain, model=model)
                        )
                        break
                    current = self.env[field.comodel_name] if field.relational else None
        self._dashboard_raise(_("The spreadsheet is refused:"), found)

    @api.model
    def _dashboard_check_consistency(self, state, page):
        """La page ne désigne que des noms qui existent dans le tableur."""
        found = state.mapping_issues()
        if page:
            values, ranges = page_tools.placeholders(page)
            found += state.page_mismatches(values, ranges)
        self._dashboard_raise(_("The page and the spreadsheet do not match:"), found)

    @api.model
    def _dashboard_has_revisions(self, dashboard):
        """Historique collaboratif : fourni par l'édition Enterprise seulement."""
        return "current_revision_uuid" in dashboard._fields

    @api.model
    def _dashboard_urls(self, dashboard):
        base = self._record_web_url(MODEL, dashboard.id).split("/odoo/")[0]
        return {"dashboard_url": "%s/odoo/dashboards?dashboard_id=%s" % (base, dashboard.id)}

    @api.model
    def _dashboard_summary(self, dashboard):
        revision = (
            dashboard.current_revision_uuid if self._dashboard_has_revisions(dashboard) else None
        )
        return {
            "id": dashboard.id,
            "name": dashboard.name,
            "section": {
                "id": dashboard.dashboard_group_id.id,
                "name": dashboard.dashboard_group_id.name,
            },
            "groups": [{"id": group.id, "name": group.full_name} for group in dashboard.group_ids],
            "is_published": dashboard.is_published,
            "has_html_content": dashboard.has_html_content,
            "revision_id": revision,
            **self._dashboard_urls(dashboard),
        }

    @api.model
    def _dashboard_result(self, message, values):
        structured = dict(values, message=message)
        text = "%s\n%s" % (message, json.dumps(values, ensure_ascii=False, default=str))
        return {
            "content": [{"type": "text", "text": text}],
            "structuredContent": structured,
        }

    @api.model
    def _dashboard_spreadsheet(self, dashboard):
        """(instantané, révisions) : l'état courant est l'instantané plus les révisions."""
        if self._dashboard_has_revisions(dashboard):
            session = dashboard.join_spreadsheet_session()
            return session["data"], session["revisions"]
        return json.loads(dashboard.spreadsheet_data), []

    # ------------------------------------------------------------------
    # dashboard_read
    # ------------------------------------------------------------------
    @mcp_tool(
        name="dashboard_read",
        title="Read Dashboard",
        description=(
            "Read a dashboard of the Odoo Dashboards application: name, section, "
            "allowed groups, visibility, HTML page and spreadsheet. 'spreadsheet' is "
            "the last snapshot and 'revisions' the changes made since then, oldest "
            "first: both together give the current state. 'revision_id' is required by "
            "dashboard_update to change the spreadsheet. Formulas are not evaluated: "
            "results are only computed in the browser. Runs as the calling user."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "dashboard_id": DASHBOARD_ID,
                "include_spreadsheet": {
                    "type": "boolean",
                    "description": "False to skip the spreadsheet, which can be large. "
                    "Default: true.",
                },
            },
            "required": ["dashboard_id"],
            "additionalProperties": False,
        },
        operation="read",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
    @api.model
    def dashboard_read(self, dashboard_id, include_spreadsheet=True):
        dashboard = self._dashboard_browse(dashboard_id, "read")
        values = dict(
            self._dashboard_summary(dashboard),
            can_write=dashboard.has_access("write"),
            html_content=dashboard.html_content or None,
        )
        if include_spreadsheet:
            data, revisions = self._dashboard_spreadsheet(dashboard)
            values.update(spreadsheet=data, revisions=revisions)
        return self._dashboard_result(
            _("Dashboard '%(name)s' (ID %(id)s)", name=dashboard.name, id=dashboard.id),
            values,
        )

    # ------------------------------------------------------------------
    # dashboard_create
    # ------------------------------------------------------------------
    @mcp_tool(
        name="dashboard_create",
        title="Create Dashboard",
        description=(
            "Create a dashboard in the Odoo Dashboards application from a spreadsheet, "
            "with an optional HTML page that displays its results. The dashboard is "
            "created unpublished: show it with dashboard_update once the figures are "
            "checked. Requires the Admin role of the Dashboards application. Runs as "
            "the calling user."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Dashboard name."},
                "section_id": {
                    "type": "integer",
                    "description": "Section ID (spreadsheet.dashboard.group).",
                },
                "group_ids": GROUP_IDS,
                "spreadsheet": {
                    "type": "object",
                    "description": "Spreadsheet in the native Odoo 18 JSON format: "
                    "sheets, pivots, lists, globalFilters. A page needs a _HTML sheet "
                    "(A name, B formula) for each data-cell, and a sheet _HTML_<name> "
                    "for each data-range.",
                },
                "html_content": HTML_CONTENT,
            },
            "required": ["name", "section_id", "group_ids", "spreadsheet"],
            "additionalProperties": False,
        },
        operation="create",
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    )
    @api.model
    def dashboard_create(self, name, section_id, group_ids, spreadsheet, html_content=None):
        model_rs = self._resolve_model(MODEL)
        self._dashboard_check_rights(model_rs, "create")
        if not isinstance(name, str) or not name.strip():
            raise UserError(_("'name' is required."))
        section = self._dashboard_check_section(section_id)
        groups = self._dashboard_check_groups(group_ids)
        page = self._dashboard_check_page(html_content or "")
        data = self._dashboard_json_arg(spreadsheet, "spreadsheet", dict)
        self._dashboard_raise(_("The spreadsheet is refused:"), sheet_tools.structure_issues(data))
        # Clés facultatives pour l'appelant, attendues par le contrôle natif des champs.
        data = {"pivots": {}, "lists": {}, "globalFilters": [], **data}
        self._dashboard_check_fields(data)
        self._dashboard_check_consistency(sheet_tools.SpreadsheetState(data), page)
        data = dict(data, revisionId="START_REVISION")
        dashboard = model_rs.create(
            {
                "name": name.strip(),
                "dashboard_group_id": section.id,
                "group_ids": [(6, 0, groups.ids)],
                "is_published": False,
                "spreadsheet_data": json.dumps(data),
                "html_content": page,
            }
        )
        return self._dashboard_result(
            _("Dashboard created, not published yet."),
            self._dashboard_summary(dashboard),
        )

    # ------------------------------------------------------------------
    # dashboard_update
    # ------------------------------------------------------------------
    @mcp_tool(
        name="dashboard_update",
        title="Update Dashboard",
        description=(
            "Change a dashboard: name, section, allowed groups, visibility in the "
            "application, HTML page, or spreadsheet. Only send what changes. "
            "Spreadsheet changes are native Odoo commands added to the history, so "
            "manual edits are kept; they are refused if somebody edited the "
            "spreadsheet since 'revision_id': read the dashboard again. Runs as the "
            "calling user."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "dashboard_id": DASHBOARD_ID,
                "name": {"type": "string", "description": "New name."},
                "section_id": {"type": "integer", "description": "New section ID."},
                "group_ids": GROUP_IDS,
                "is_published": {
                    "type": "boolean",
                    "description": "Show (true) or hide (false) the dashboard in the "
                    "application. Hiding does not restrict access: groups do.",
                },
                "html_content": HTML_CONTENT,
                "commands": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Spreadsheet commands, applied in order. Allowed: "
                    + ", ".join(sorted(sheet_tools.COMMANDS))
                    + ". 'col' and 'row' start at 0.",
                },
                "revision_id": {
                    "type": "string",
                    "description": "'revision_id' given by the last read. Required with "
                    "'commands'.",
                },
            },
            "required": ["dashboard_id"],
            "additionalProperties": False,
        },
        operation="write",
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    )
    @api.model
    def dashboard_update(
        self,
        dashboard_id,
        name=None,
        section_id=None,
        group_ids=None,
        is_published=None,
        html_content=None,
        commands=None,
        revision_id=None,
    ):
        dashboard = self._dashboard_browse(dashboard_id, "write")
        values = {}
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                raise UserError(_("'name' is required."))
            values["name"] = name.strip()
        if section_id is not None:
            values["dashboard_group_id"] = self._dashboard_check_section(section_id).id
        if group_ids is not None:
            groups = self._dashboard_check_groups(group_ids)
            values["group_ids"] = [(6, 0, groups.ids)]
        if is_published is not None:
            if not isinstance(is_published, bool):
                raise UserError(_("'is_published' must be true or false."))
            values["is_published"] = is_published
        if html_content is not None:
            values["html_content"] = self._dashboard_check_page(html_content)
        if commands is not None:
            commands = self._dashboard_json_arg(commands, "commands", list)
        if not values and not commands:
            raise UserError(_("Nothing to change."))
        if commands or "html_content" in values:
            page = values["html_content"] if "html_content" in values else dashboard.html_content
            self._dashboard_check_update(dashboard, commands, revision_id, page or "")
        if commands:
            self._dashboard_apply_commands(dashboard, commands, revision_id)
        if values:
            dashboard.write(values)
        return self._dashboard_result(_("Dashboard updated."), self._dashboard_summary(dashboard))

    @api.model
    def _dashboard_conflict(self):
        return _(
            "The spreadsheet changed since it was read. Read the dashboard again, check "
            "that the change still makes sense, then retry."
        )

    @api.model
    def _dashboard_state(self, dashboard):
        data, revisions = self._dashboard_spreadsheet(dashboard)
        return sheet_tools.SpreadsheetState(data, revisions)

    @api.model
    def _dashboard_check_update(self, dashboard, commands, revision_id, page):
        """Contrôle les commandes et la cohérence page/tableur avant toute écriture."""
        if commands:
            if not self._dashboard_has_revisions(dashboard):
                raise UserError(
                    _(
                        "Changing the spreadsheet by commands needs the Odoo Enterprise "
                        "spreadsheet edition. Send the page only."
                    )
                )
            if not revision_id or revision_id != dashboard.current_revision_uuid:
                raise UserError(self._dashboard_conflict())
        state = self._dashboard_state(dashboard)
        if commands:
            try:
                state.check_and_apply(commands)
            except sheet_tools.SpreadsheetError as err:
                raise UserError(str(err)) from err
        self._dashboard_check_consistency(state, page)

    @api.model
    def _dashboard_apply_commands(self, dashboard, commands, revision_id):
        """Ajoute une révision native, comme le ferait l'éditeur du tableur."""
        accepted = dashboard.dispatch_spreadsheet_message(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": revision_id,
                "nextRevisionId": str(uuid.uuid4()),
                "commands": commands,
            }
        )
        if not accepted:
            raise UserError(self._dashboard_conflict())
        dashboard.invalidate_recordset(["current_revision_uuid"])
