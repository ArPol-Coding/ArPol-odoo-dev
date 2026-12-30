from odoo import api, fields, models


class ContractContract(models.Model):
    _inherit = "contract.contract"

    timesheet_count = fields.Integer(
        string="Timesheets", compute="_compute_timesheet_count"
    )

    @api.depends("contract_line_ids")
    def _compute_timesheet_count(self):
        groups = self.env["account.analytic.line"]._read_group(
            [("contract_id", "in", self.ids)], ["contract_id"], ["__count"]
        )
        counts = {contract.id: count for contract, count in groups}
        for contract in self:
            contract.timesheet_count = counts.get(contract.id, 0)

    def action_view_timesheets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Timesheets"),
            "res_model": "account.analytic.line",
            "view_mode": "list,form",
            "domain": [("contract_id", "=", self.id)],
            "context": {"create": False},
        }
