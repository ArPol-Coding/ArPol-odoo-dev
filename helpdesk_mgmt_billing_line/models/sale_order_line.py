from odoo import api, models
from odoo.osv import expression


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        # Le champ « Ligne de facturation » du ticket est une référence : elle
        # n'a pas de domaine, le client passe donc le contexte du ticket.
        context = self.env.context
        partner_id = context.get("helpdesk_billing_partner_id")
        if partner_id:
            args = expression.AND(
                [
                    args or [],
                    self._sellable_lines_domain(),
                    self._domain_sale_line_service(),
                    [
                        ("order_partner_id", "child_of", partner_id),
                        (
                            "company_id",
                            "=",
                            context.get("helpdesk_billing_company_id")
                            or self.env.company.id,
                        ),
                    ],
                ]
            )
        return super().name_search(name, args, operator, limit)
