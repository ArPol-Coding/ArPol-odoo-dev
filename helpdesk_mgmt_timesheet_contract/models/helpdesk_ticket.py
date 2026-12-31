from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import unquote


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    contract_line_id = fields.Many2one(
        comodel_name="contract.line",
        string="Contract Line",
        tracking=True,
        index="btree_not_null",
        domain=lambda self: str(self._domain_contract_line_id()),
        help="Contract line to which the time spent on this ticket is "
        "attached. The timesheets of the ticket inherit it, and the quantity "
        "of a contract line using the 'Helpdesk Timesheets' formula is the "
        "sum of the timesheets attached to it.",
    )

    def _domain_contract_line_id(self):
        # unquote : le domaine est évalué par le client, sur les valeurs du formulaire
        return [
            ("contract_id.contract_type", "=", "sale"),
            ("contract_id.company_id", "=", unquote("company_id")),
            ("partner_id", "child_of", unquote("commercial_partner_id")),
        ]

    @api.constrains("contract_line_id", "company_id")
    def _check_contract_line_id(self):
        for ticket in self.filtered("contract_line_id"):
            contract = ticket.contract_line_id.sudo().contract_id
            if contract.contract_type != "sale":
                raise ValidationError(
                    _(
                        "The contract %(contract)s is not a sale contract: it cannot "
                        "be linked to the ticket %(ticket)s.",
                        contract=contract.display_name,
                        ticket=ticket.display_name,
                    )
                )
            if contract.company_id != ticket.company_id:
                raise ValidationError(
                    _(
                        "The contract %(contract)s belongs to another company than "
                        "the ticket %(ticket)s.",
                        contract=contract.display_name,
                        ticket=ticket.display_name,
                    )
                )

    @api.onchange("partner_id")
    def _onchange_partner_id_contract_line(self):
        # La ligne choisie doit appartenir au client du ticket.
        for ticket in self.filtered("contract_line_id"):
            line_partner = ticket.contract_line_id.sudo().partner_id
            if line_partner.commercial_partner_id != ticket.commercial_partner_id:
                ticket.contract_line_id = False

    def write(self, vals):
        if "contract_line_id" not in vals:
            return super().write(vals)
        # Ordre imposé par les modules qui lisent la ligne de vente des feuilles :
        # une ligne retirée du ticket est retirée des feuilles avant l'écriture
        # (sinon une feuille recalculée sur la vente porterait un instant les deux
        # lignes), une ligne ajoutée l'est après (le recalcul de la vente a alors
        # déjà vidé la ligne de vente).
        clearing = not vals["contract_line_id"]
        if clearing:
            self._propagate_contract_line_to_timesheets(self.env["contract.line"])
        res = super().write(vals)
        if not clearing:
            self._propagate_contract_line_to_timesheets()
        return res

    def _propagate_contract_line_to_timesheets(self, new_line=None):
        # sudo : le ticket peut porter les feuilles d'autres employés
        timesheets = self.sudo().timesheet_ids
        timesheets._follow_ticket_contract_line(new_line)
