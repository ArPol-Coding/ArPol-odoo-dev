from odoo import api, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    def _is_contract_line_followed(self):
        # Une feuille déjà facturée sur une vente, ou dont la ligne de vente a été
        # choisie à la main, ne bascule pas sur le contrat : elle serait facturée
        # deux fois.
        followed = super()._is_contract_line_followed()
        if followed and (
            not self._is_not_billed() or (self.is_so_line_edited and self.so_line)
        ):
            return False
        return followed

    @api.depends("ticket_id.sale_line_id")
    def _compute_so_line(self):
        # La dépendance manque à helpdesk_mgmt_timesheet_sale : sans elle, changer
        # la ligne de vente du ticket ne recalcule pas les feuilles existantes
        # (le calcul d'origine épargne déjà les feuilles facturées ou saisies à la
        # main). Les feuilles figées sur un contrat (période facturée, validée,
        # saisie manuelle) restent hors vente : l'état lu est celui des
        # protections, jamais la ligne de contrat du ticket, pour ne pas dépendre
        # de l'ordre des recalculs.
        locked = self.filtered(
            lambda line: line.contract_line_id and line._is_contract_line_locked()
        )
        super(AccountAnalyticLine, self - locked)._compute_so_line()
