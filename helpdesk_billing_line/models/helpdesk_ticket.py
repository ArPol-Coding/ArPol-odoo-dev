from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    billing_line = fields.Reference(
        selection=[
            ("sale.order.line", "Sales Order Item"),
            ("contract.line", "Contract Line"),
        ],
        string="Billing Line",
        compute="_compute_billing_line",
        inverse="_inverse_billing_line",
        help="Line on which the time spent on this ticket is billed: a sales "
        "order item or a contract line, never both. Choosing one empties the "
        "other.",
    )

    @api.depends("sale_line_id", "contract_line_id")
    def _compute_billing_line(self):
        for ticket in self:
            ticket.billing_line = (
                ticket.contract_line_id or ticket.sale_line_id or False
            )

    def _inverse_billing_line(self):
        for ticket in self:
            line = ticket.billing_line
            model = line._name if line else False
            ticket.write(
                {
                    "sale_line_id": line.id if model == "sale.order.line" else False,
                    "contract_line_id": line.id if model == "contract.line" else False,
                }
            )

    @api.constrains("sale_line_id", "contract_line_id")
    def _check_billing_line_exclusive(self):
        for ticket in self:
            if ticket.sale_line_id and ticket.contract_line_id:
                raise ValidationError(
                    _(
                        "The ticket %(ticket)s cannot be billed on a sales order "
                        "item and on a contract line at the same time.",
                        ticket=ticket.display_name,
                    )
                )

    @api.depends(
        "partner_id",
        "use_helpdesk_sale_timesheet",
        "project_id.pricing_type",
        "project_id.sale_line_id",
    )
    def _compute_sale_line_id(self):
        # Le calcul d'Enterprise propose une ligne de vente par défaut : il ne
        # doit pas la remettre sur un ticket facturé sur un contrat.
        on_contract = self.filtered("contract_line_id")
        on_contract.sale_line_id = False
        super(HelpdeskTicket, self - on_contract)._compute_sale_line_id()

    @api.model
    def _clear_other_billing_line(self, vals):
        """Une ligne renseignée vide l'autre, sauf si l'appelant fournit les deux
        (la contrainte tranche alors)."""
        if vals.get("contract_line_id") and "sale_line_id" not in vals:
            vals["sale_line_id"] = False
        elif vals.get("sale_line_id") and "contract_line_id" not in vals:
            vals["contract_line_id"] = False
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._clear_other_billing_line(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._clear_other_billing_line(vals)
        return super().write(vals)
