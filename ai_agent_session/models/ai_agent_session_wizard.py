# -*- coding: utf-8 -*-
# Wizard ouvert par le bouton "AI Agent" du chatter : lance une session sur IArPol. Mêmes options
# (modèle, permission) que l'action serveur "AI Agent".
from odoo import _, api, fields, models

from .ai_selections import (
    AI_AGENT_MODEL_HELP,
    AI_AGENT_PERMISSION_DEFAULT,
    AI_AGENT_PERMISSION_HELP,
    AI_AGENT_PERMISSION_SELECTION,
)


class AiAgentSessionWizard(models.TransientModel):
    _name = 'ai.agent.session.wizard'
    _description = 'Launch an AI Agent session from the chatter'

    res_model = fields.Char(required=True)
    res_id = fields.Integer(required=True)
    summary = fields.Char(
        string="Title", compute='_compute_summary', store=True, readonly=False,
        help="Names the session in IArPol and in the chatter notes. Defaults to the record's name.",
    )
    request = fields.Text(string="Request", required=True)
    ai_model_id = fields.Many2one(
        'ai.agent.model', string="AI Model", domain=[('active', '=', True)], help=AI_AGENT_MODEL_HELP,
        default=lambda self: self.env.user.ai_agent_default_model_id.id,
    )
    ai_permission = fields.Selection(
        AI_AGENT_PERMISSION_SELECTION, string="Permissions", default=AI_AGENT_PERMISSION_DEFAULT,
        required=True, help=AI_AGENT_PERMISSION_HELP,
    )

    @api.depends('res_model', 'res_id')
    def _compute_summary(self):
        # Calculé (et non valeur par défaut) : l'assistant créé par code ou par MCP, sans contexte,
        # reçoit aussi le nom de l'enregistrement.
        for wizard in self:
            record = wizard._get_target_record()
            wizard.summary = record.display_name if record else False

    def _get_target_record(self):
        self.ensure_one()
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return None
        record = self.env[self.res_model].browse(self.res_id).exists()
        return record or None

    def action_launch(self):
        self.ensure_one()
        self.env['ai.agent.launcher']._ai_agent_launch(
            self.env[self.res_model].browse(self.res_id), self.request,
            label=self.summary, model=self.ai_model_id.code, permission=self.ai_permission,
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("AI Agent session started. Its reference is in the chatter."),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
