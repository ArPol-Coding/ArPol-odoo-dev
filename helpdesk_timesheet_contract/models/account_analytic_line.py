from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    contract_line_id = fields.Many2one(
        comodel_name="contract.line",
        string="Contract Line",
        index="btree_not_null",
        domain="[('contract_id.contract_type', '=', 'sale'),"
        " ('contract_id.company_id', '=', company_id)]",
        help="Contract line to which this time is attached. It is taken from the "
        "ticket unless it has been changed manually, or if the period of the "
        "contract line is already invoiced or the timesheet validated.",
    )
    contract_id = fields.Many2one(
        comodel_name="contract.contract",
        related="contract_line_id.contract_id",
        string="Contract",
        store=True,
        index="btree_not_null",
    )
    is_contract_line_edited = fields.Boolean(
        string="Contract Line Edited",
        copy=False,
        help="Set when the contract line differs from the one of the ticket: "
        "the line is then no longer updated from the ticket.",
    )

    # La ligne n'est pas un champ calculé : une feuille doit pouvoir garder sa
    # valeur quand le ticket change (saisie manuelle, période facturée). La
    # propagation depuis le ticket est explicite (création, écriture du ticket).

    def _get_ticket_contract_line(self, ticket_id=None):
        ticket = self.env["helpdesk.ticket"].sudo().browse(ticket_id)
        return ticket.contract_line_id

    def _is_contract_line_followed(self):
        """Vrai si la ligne de contrat peut être reprise du ticket : ni saisie
        manuelle, ni feuille validée, ni date déjà couverte par une facture."""
        self.ensure_one()
        if self.is_contract_line_edited or self.validated:
            return False
        last_invoiced = self.contract_line_id.sudo().last_date_invoiced
        return not (last_invoiced and self.date and self.date <= last_invoiced)

    def _is_contract_line_manual(self):
        """Vrai si la ligne de contrat diffère de celle du ticket."""
        self.ensure_one()
        return self.contract_line_id != self.helpdesk_ticket_id.sudo().contract_line_id

    def _update_contract_line_edited(self):
        # Une valeur écrite explicitement et différente de celle du ticket est une
        # saisie manuelle ; l'égaler à celle du ticket remet la feuille en suivi.
        self.ensure_one()
        edited = self._is_contract_line_manual()
        if self.is_contract_line_edited != edited:
            self.is_contract_line_edited = edited

    def _follow_ticket_contract_line(self):
        for line in self:
            if line._is_contract_line_followed():
                new = line.helpdesk_ticket_id.sudo().contract_line_id
                if line.contract_line_id != new:
                    line.contract_line_id = new

    @api.onchange("helpdesk_ticket_id")
    def _onchange_helpdesk_ticket_id_contract_line(self):
        for line in self:
            if line.helpdesk_ticket_id and not line.is_contract_line_edited:
                line.contract_line_id = line.helpdesk_ticket_id.contract_line_id

    @api.model_create_multi
    def create(self, vals_list):
        explicit = []
        for vals in vals_list:
            explicit.append("contract_line_id" in vals)
            ticket_id = vals.get("helpdesk_ticket_id") or self.env.context.get(
                "default_helpdesk_ticket_id"
            )
            if ticket_id and not explicit[-1]:
                vals["contract_line_id"] = self._get_ticket_contract_line(
                    ticket_id
                ).id
        lines = super().create(vals_list)
        for line, vals, is_explicit in zip(lines, vals_list, explicit):
            if is_explicit and "is_contract_line_edited" not in vals:
                line._update_contract_line_edited()
        return lines

    def write(self, vals):
        follow = self.env["account.analytic.line"]
        if "helpdesk_ticket_id" in vals and "contract_line_id" not in vals:
            follow = self.filtered(lambda line: line._is_contract_line_followed())
        res = super().write(vals)
        if follow:
            follow._follow_ticket_contract_line()
        if "contract_line_id" in vals and "is_contract_line_edited" not in vals:
            for line in self:
                line._update_contract_line_edited()
        return res
