from markupsafe import Markup
from odoo import _, api, models
from odoo.addons.mcp_server.controllers import utils
from odoo.exceptions import AccessError, UserError

STATEMENT_LINE_MODEL = "account.bank.statement.line"
RECONCILE_METHOD = "mcp_reconcile"
UNDO_METHOD = "action_undo_reconciliation"
# Même groupe que les droits natifs de l'écran de rapprochement (bank.rec.widget)
RECONCILE_GROUP = "account.group_account_user"
# Ajout à la description de l'outil d'origine, lu par les clients MCP (en anglais)
RECONCILE_DESCRIPTION = (
    " Bank reconciliation: on model 'account.bank.statement.line', the method "
    "'mcp_reconcile' matches ONE bank statement line (record_ids=[id]) with open "
    "invoice journal items (kwargs={'move_line_ids': [account.move.line ids]}). The "
    "invoices must be posted, open, of the same company, partner and currency as the "
    "statement line, and their open amounts must add up exactly to its amount; "
    "otherwise nothing is written and the error gives the reason. The method "
    "'action_undo_reconciliation' undoes the reconciliation of ONE line "
    "(record_ids=[id], no other argument)."
)


class McpToolsReconcile(models.AbstractModel):
    """Rapprochement bancaire contrôlé, dans l'outil ``call_model_method``.

    La méthode native est privée (``bank.rec.widget._action_validate``) et ne contrôle
    ni le groupe comptable ni la correspondance des montants. L'outil d'origine
    reconnaît ici une opération de plus, ``mcp_reconcile``. L'annulation native,
    ``action_undo_reconciliation``, passe par les mêmes contrôles d'accès. Tout autre
    appel lui est transmis tel quel. Le module ne dépend pas de la comptabilité : sans
    l'écran de rapprochement d'Odoo Enterprise, rien ne change.
    """

    _inherit = "mcp.mixin"

    @api.model
    def _mcp_reconcile_available(self):
        return "bank.rec.widget" in self.env and STATEMENT_LINE_MODEL in self.env

    @api.model
    def _get_mcp_tools(self):
        index = super()._get_mcp_tools()
        if not self._mcp_reconcile_available() or "call_model_method" not in index:
            return index
        # Copie : l'index d'origine est en cache et ne doit pas être modifié
        meta = dict(index["call_model_method"])
        meta["description"] += RECONCILE_DESCRIPTION
        return {**index, "call_model_method": meta}

    # Sans décorateur ``mcp_tool`` : l'outil garde son nom, son schéma, ses options
    @api.model
    def call_model_method(self, model, method, record_ids=None, args=None, kwargs=None):
        if (
            model == STATEMENT_LINE_MODEL
            and isinstance(method, str)
            and self._mcp_reconcile_available()
        ):
            if method.strip() == RECONCILE_METHOD:
                return self._mcp_reconcile(record_ids, args, kwargs)
            if method.strip() == UNDO_METHOD:
                return self._mcp_undo_reconcile(record_ids, args, kwargs)
        return super().call_model_method(
            model, method, record_ids=record_ids, args=args, kwargs=kwargs
        )

    # ------------------------------------------------------------------
    # Rapprochement
    # ------------------------------------------------------------------
    @api.model
    def _mcp_reconcile(self, record_ids, method_args, method_kwargs):
        self._mcp_reconcile_check_access()
        line_id, move_line_ids = self._mcp_reconcile_parse(
            record_ids, method_args, method_kwargs
        )
        st_line = self._mcp_reconcile_get_line(line_id)
        self._mcp_reconcile_check_line(st_line)
        # Le traitement se fait dans la société de la ligne, quelle que soit la société
        # par défaut de l'utilisateur
        st_line = st_line.with_company(st_line.company_id)
        amls = self._mcp_reconcile_get_amls(st_line, move_line_ids)
        self._mcp_reconcile_check_amount(st_line, amls)
        with self.env.cr.savepoint():
            self._mcp_reconcile_apply(st_line, amls)
            self._mcp_reconcile_log(st_line, amls)
        return self._mcp_reconcile_result(st_line, amls)

    @api.model
    def _mcp_reconcile_check_access(self):
        """Appels de méthodes permis par MCP, puis groupe comptable."""
        self._resolve_model(STATEMENT_LINE_MODEL)
        self._resolve_model("account.move.line")
        if not utils.check_model_method_allowed(self.env, STATEMENT_LINE_MODEL):
            raise AccessError(
                _(
                    "Method calls are not enabled for model '%s' via MCP.",
                    STATEMENT_LINE_MODEL,
                )
            )
        # Contrôle indispensable : les droits d'accès du groupe Facturation suffisent à
        # modifier des écritures et des lettrages, donc à passer la méthode native.
        if not self.env.user.has_group(RECONCILE_GROUP):
            raise AccessError(
                _(
                    "Only accountants (group Bookkeeper) can reconcile bank lines or "
                    "undo a reconciliation."
                )
            )

    @api.model
    def _mcp_reconcile_parse(self, record_ids, method_args, method_kwargs):
        if method_args:
            raise UserError(
                _("Pass the journal items in 'kwargs': {'move_line_ids': [ids]}.")
            )
        method_kwargs = {} if method_kwargs is None else method_kwargs
        if not isinstance(method_kwargs, dict) or set(method_kwargs) != {
            "move_line_ids"
        }:
            raise UserError(
                _("'kwargs' must contain 'move_line_ids' and nothing else.")
            )
        return self._mcp_reconcile_line_id(record_ids), self._mcp_reconcile_ids(
            method_kwargs["move_line_ids"], "move_line_ids"
        )

    @api.model
    def _mcp_reconcile_line_id(self, record_ids):
        line_ids = self._mcp_reconcile_ids(record_ids, "record_ids")
        if len(line_ids) != 1:
            raise UserError(
                _(
                    "Only one bank statement line per call is allowed (%s given).",
                    len(line_ids),
                )
            )
        return line_ids[0]

    @api.model
    def _mcp_reconcile_ids(self, value, name):
        value = self._translation_json_arg(value, name)
        # ``type`` et non ``isinstance`` : un booléen est aussi un entier
        if (
            not isinstance(value, list)
            or not value
            or any(type(item) is not int or item <= 0 for item in value)
        ):
            raise UserError(_("'%s' must be a non-empty list of record IDs.", name))
        if len(set(value)) != len(value):
            raise UserError(_("'%s' contains the same ID several times.", name))
        return value

    @api.model
    def _mcp_reconcile_get_line(self, line_id):
        """Ligne validée d'une société autorisée (rapprochement et annulation)."""
        st_line = self.env[STATEMENT_LINE_MODEL].browse(line_id).exists()
        if not st_line:
            raise UserError(_("Bank statement line %s does not exist.", line_id))
        st_line.check_access("read")
        allowed_ids = self._mcp_gates()._mcp_reconcile_company_ids()
        company = st_line.company_id
        if company.id not in allowed_ids or company not in self.env.user.company_ids:
            raise AccessError(
                _(
                    "Bank reconciliation through MCP is not allowed for the company "
                    "of this line (%s). An administrator can allow it in the MCP "
                    "Server settings.",
                    company.sudo().display_name,
                )
            )
        if st_line.move_id.state != "posted":
            raise UserError(_("The entry of the bank statement line is not posted."))
        return st_line

    @api.model
    def _mcp_reconcile_check_line(self, st_line):
        if st_line.is_reconciled:
            raise UserError(_("The bank statement line is already reconciled."))
        if st_line.currency_id.is_zero(st_line.amount):
            raise UserError(_("The amount of the bank statement line is zero."))
        if st_line.foreign_currency_id:
            raise UserError(
                _("Bank statement lines with a foreign currency are not supported.")
            )

    @api.model
    def _mcp_reconcile_get_amls(self, st_line, move_line_ids):
        amls = st_line.env["account.move.line"].browse(move_line_ids).exists()
        missing = sorted(set(move_line_ids) - set(amls.ids))
        if missing:
            raise UserError(
                _("Journal items not found: %s.", ", ".join(map(str, missing)))
            )
        # Société comparée avant le contrôle des droits : hors de la société de la
        # ligne, les règles multi-société refuseraient avec un message moins clair
        if amls.sudo().company_id != st_line.company_id:
            raise UserError(
                _("The journal items must belong to the company of the bank line.")
            )
        amls.check_access("read")
        sign = 1 if st_line.amount > 0 else -1
        for aml in amls:
            reason = self._mcp_reconcile_aml_refusal(st_line, aml, sign)
            if reason:
                raise UserError(
                    _(
                        "Journal item %(id)s (%(entry)s): %(reason)s",
                        id=aml.id,
                        entry=aml.move_id.display_name,
                        reason=reason,
                    )
                )
        partners = amls.partner_id.commercial_partner_id
        if len(partners) != 1 or not all(aml.partner_id for aml in amls):
            raise UserError(_("The invoices must all have the same partner."))
        line_partner = st_line.partner_id.commercial_partner_id
        if line_partner and line_partner != partners:
            raise UserError(
                _("The partner of the invoices is not the partner of the bank line.")
            )
        return amls

    @api.model
    def _mcp_reconcile_aml_refusal(self, st_line, aml, sign):
        """Raison du refus d'une ligne d'écriture, ou ``None``."""
        if not aml.move_id.is_invoice() or aml.account_id.account_type not in (
            "asset_receivable",
            "liability_payable",
        ):
            return _("it is not the receivable or payable line of an invoice.")
        if aml.parent_state != "posted":
            return _("the invoice is not posted.")
        if aml.reconciled or aml.currency_id.is_zero(aml.amount_residual_currency):
            return _("it is already paid or reconciled.")
        if aml.currency_id != st_line.currency_id:
            return _("its currency is not the currency of the bank line.")
        if aml.amount_residual_currency * sign < 0:
            return _("its direction does not match the bank line.")
        return None

    @api.model
    def _mcp_reconcile_check_amount(self, st_line, amls):
        total = sum(amls.mapped("amount_residual_currency"))
        if st_line.currency_id.compare_amounts(total, st_line.amount):
            raise UserError(
                _(
                    "The open amount of the invoices (%(total)s) is not equal to the "
                    "amount of the bank line (%(amount)s).",
                    total=st_line.currency_id.format(total),
                    amount=st_line.currency_id.format(st_line.amount),
                )
            )

    @api.model
    def _mcp_reconcile_apply(self, st_line, amls):
        """Appelle la méthode native et refuse tout résultat autre qu'un solde exact."""
        widget = (
            st_line.env["bank.rec.widget"]
            .with_context(default_st_line_id=st_line.id)
            .new({})
        )
        widget._action_add_new_amls(amls, allow_partial=False)
        # Une ligne d'escompte, de change ou d'équilibrage serait un écart
        extra = widget.line_ids.filtered(
            lambda line: line.flag not in ("liquidity", "new_aml")
        )
        matched = widget.line_ids.filtered(lambda line: line.flag == "new_aml")
        if extra or widget.state != "valid" or matched.source_aml_id != amls:
            raise UserError(
                _(
                    "Odoo would add a difference (discount, exchange rate or open "
                    "balance) to this reconciliation: do it in Odoo."
                )
            )
        widget._action_validate()
        if not st_line.is_reconciled or not all(aml.reconciled for aml in amls):
            raise UserError(
                _("Odoo did not fully reconcile the line: nothing was written.")
            )

    @api.model
    def _mcp_reconcile_log(self, st_line, amls):
        """Note interne sur l'écriture bancaire (auteur et date : ceux du message)."""
        items = Markup("").join(
            Markup("<li>%s (%s)</li>") % (move._get_html_link(), ids)
            for move, ids in (
                (move, ", ".join(str(aml.id) for aml in amls if aml.move_id == move))
                for move in amls.move_id
            )
        )
        st_line.move_id.message_post(
            body=Markup("<p>%s</p><ul>%s</ul>")
            % (
                _(
                    "Bank line %(id)s reconciled through MCP by %(user)s, amount "
                    "%(amount)s, with:",
                    id=st_line.id,
                    user=self.env.user.name,
                    amount=st_line.currency_id.format(st_line.amount),
                ),
                items,
            ),
            subtype_xmlid="mail.mt_note",
        )

    @api.model
    def _mcp_reconcile_result(self, st_line, amls):
        """Même format de réponse que l'outil d'origine."""
        result = {
            "reconciled": st_line.is_reconciled,
            "statement_line_id": st_line.id,
            "bank_entry": st_line.move_id.name,
            "amount": st_line.amount,
            "currency": st_line.currency_id.name,
            "company": st_line.company_id.name,
            "invoices": [
                {
                    "id": move.id,
                    "name": move.name,
                    "partner": move.commercial_partner_id.display_name,
                    "move_line_ids": [aml.id for aml in amls if aml.move_id == move],
                    "amount_residual": move.amount_residual,
                    "payment_state": move.payment_state,
                }
                for move in amls.move_id
            ],
        }
        message = _(
            "Bank line %(line)s reconciled with %(invoices)s.",
            line=st_line.id,
            invoices=", ".join(amls.move_id.mapped("name")),
        )
        return {
            "content": [{"type": "text", "text": message}],
            "structuredContent": {
                "success": True,
                "result": result,
                "message": message,
            },
        }

    # ------------------------------------------------------------------
    # Annulation
    # ------------------------------------------------------------------
    @api.model
    def _mcp_undo_reconcile(self, record_ids, method_args, method_kwargs):
        """Annulation native, après les mêmes contrôles d'accès que le rapprochement."""
        self._mcp_reconcile_check_access()
        if method_args or method_kwargs:
            raise UserError(_("'%s' takes no argument.", UNDO_METHOD))
        st_line = self._mcp_reconcile_get_line(self._mcp_reconcile_line_id(record_ids))
        st_line = st_line.with_company(st_line.company_id)
        _liquidity_lines, _suspense_lines, other_lines = st_line._seek_for_lines()
        if not other_lines:
            raise UserError(_("The bank statement line is not reconciled."))
        # Relevé avant l'annulation, qui supprime les lettrages
        partials = other_lines.matched_debit_ids | other_lines.matched_credit_ids
        moves = (
            partials.debit_move_id.move_id | partials.credit_move_id.move_id
        ) - st_line.move_id
        with self.env.cr.savepoint():
            st_line.action_undo_reconciliation()
            if st_line.is_reconciled or st_line._seek_for_lines()[2]:
                raise UserError(
                    _("Odoo did not undo the reconciliation: nothing was written.")
                )
            self._mcp_undo_reconcile_log(st_line, moves)
        return self._mcp_undo_reconcile_result(st_line, moves)

    @api.model
    def _mcp_undo_reconcile_log(self, st_line, moves):
        """Note interne sur l'écriture bancaire (auteur et date : ceux du message)."""
        items = Markup("").join(
            Markup("<li>%s</li>") % move._get_html_link() for move in moves
        )
        st_line.move_id.message_post(
            body=Markup("<p>%s</p><ul>%s</ul>")
            % (
                _(
                    "Reconciliation of bank line %(id)s undone through MCP by "
                    "%(user)s, amount %(amount)s. It was reconciled with:",
                    id=st_line.id,
                    user=self.env.user.name,
                    amount=st_line.currency_id.format(st_line.amount),
                ),
                items or Markup("<li>-</li>"),
            ),
            subtype_xmlid="mail.mt_note",
        )

    @api.model
    def _mcp_undo_reconcile_result(self, st_line, moves):
        result = {
            "reconciled": st_line.is_reconciled,
            "statement_line_id": st_line.id,
            "bank_entry": st_line.move_id.name,
            "company": st_line.company_id.name,
            "entries": [
                {
                    "id": move.id,
                    "name": move.name,
                    "amount_residual": move.amount_residual,
                    "payment_state": move.payment_state,
                }
                for move in moves
            ],
        }
        message = _("Reconciliation of bank line %s undone.", st_line.id)
        return {
            "content": [{"type": "text", "text": message}],
            "structuredContent": {
                "success": True,
                "result": result,
                "message": message,
            },
        }
