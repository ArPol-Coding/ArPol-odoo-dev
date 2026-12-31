from odoo import api, models
from odoo.osv import expression


class ContractLine(models.Model):
    _inherit = "contract.line"

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        # Voir sale.order.line : même contexte, même restriction que le domaine
        # du champ contract_line_id du ticket.
        context = self.env.context
        partner_id = context.get("helpdesk_billing_partner_id")
        if partner_id:
            args = expression.AND(
                [
                    args or [],
                    [
                        ("contract_id.contract_type", "=", "sale"),
                        ("partner_id", "child_of", partner_id),
                        (
                            "contract_id.company_id",
                            "=",
                            context.get("helpdesk_billing_company_id")
                            or self.env.company.id,
                        ),
                    ],
                ]
            )
        return super().name_search(name, args, operator, limit)
