from odoo import fields, models


class ContractLine(models.Model):
    _inherit = "contract.line"

    timesheet_ids = fields.One2many(
        comodel_name="account.analytic.line",
        inverse_name="contract_line_id",
        string="Timesheets",
    )

    def _get_helpdesk_timesheet_quantity(self, period_first_date, period_last_date):
        """Heures rattachées à la ligne sur la période, dans l'unité de la ligne.

        Les lignes analytiques liées à un produit (lignes de facture) sont
        exclues : seules les feuilles de temps comptent.
        """
        self.ensure_one()
        groups = (
            self.env["account.analytic.line"]
            .sudo()
            ._read_group(
                [
                    ("contract_line_id", "=", self.id),
                    ("product_id", "=", False),
                    ("date", ">=", period_first_date),
                    ("date", "<=", period_last_date),
                ],
                ["product_uom_id"],
                ["unit_amount:sum"],
            )
        )
        quantity = 0.0
        for uom, amount in groups:
            if uom and self.uom_id and uom.category_id == self.uom_id.category_id:
                amount = uom._compute_quantity(amount, self.uom_id, round=False)
            quantity += amount
        return quantity
