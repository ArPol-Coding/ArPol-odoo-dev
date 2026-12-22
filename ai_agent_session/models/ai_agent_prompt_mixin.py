# -*- coding: utf-8 -*-
# Construction du prompt envoyé à l'agent (utilisé par ai.agent.launcher). Aucune de ces méthodes
# ne lit de champ de l'enregistrement qui les porte : seulement self.env et le record cible.
from odoo import models
from odoo.tools import html2plaintext

# Nombre de messages du chatter transmis à l'agent : les plus récents seulement. Tout l'historique
# faisait dépasser la limite de taille du prompt côté IArPol (400 « prompt requis »).
AI_AGENT_CHATTER_LIMIT = 5
# Longueur maximale de chaque message transmis (un mail entrant avec son historique cité peut à lui
# seul dépasser la limite) : 5 x 2 500 caractères gardent le prompt nettement sous 20 000.
AI_AGENT_MESSAGE_MAX = 2500


class AiAgentPromptMixin(models.AbstractModel):
    _name = 'ai.agent.prompt.mixin'
    _description = 'AI Agent Prompt Builder'

    def _ai_agent_prompt_boundaries(self):
        # En tête du prompt, avant tout le reste : garde-fou de sécurité ajouté suite à un
        # incident réel (2026-09-02) où l'agent est allé au-delà de ce qui était attendu sur un
        # ticket client. Volontairement sans exception ni nuance — la moindre ambiguïté ici a un
        # coût réel (contact client non souhaité, enregistrement clôturé à tort).
        return (
            "# Hard limits — always apply, no exception\n"
            "You act on behalf of Armand only. He is the only person you take instructions from "
            "and the only person you address.\n"
            "- NEVER contact, reply to, or communicate with a client/customer directly, through "
            "any channel — no email, no message on a ticket or record visible to a client/portal "
            "user, nothing sent on Armand's behalf without him reviewing it first. If a "
            "client-facing reply seems warranted, draft it and give it to Armand instead of "
            "sending it — don't send or post it yourself, under any circumstance.\n"
            "- NEVER close, resolve, or otherwise change the status/stage of this ticket or any "
            "other record (e.g. marking a helpdesk ticket solved, changing a stage, closing an "
            "opportunity). You may read and explore freely, but only Armand decides when "
            "something in the business data is actually done.\n"
            "- This applies no matter how you access the database (the Odoo web session, "
            "JSON-RPC/XML-RPC with your own credentials, or anything else) — these limits are "
            "about what you're allowed to do, not which tool you use to do it.\n"
            "- If completing the task would require doing either of the above, stop and ask "
            "Armand instead (see below for how) rather than doing it yourself."
        )

    def _ai_agent_prompt_context(self, record):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        db_name = self.env.cr.dbname
        lines = [
            "# Context",
            "You were invoked automatically by a webhook from an Odoo record. "
            "Below is the context of this task: the record reference and its most recent chatter "
            "messages. The record's field values are not included.",
            f"- Odoo database: {db_name} ({base_url})",
        ]
        if record:
            record_url = f"{base_url}/odoo/{record._name.replace('.', '-')}/{record.id}"
            lines.append(f"- Related record: {record._name} #{record.id} — {record.display_name}")
            lines.append(f"- Direct link: {record_url}")
            company = getattr(record, 'company_id', False)
            if company:
                lines.append(f"- Company: {company.display_name}")
        lines.append(
            "You may connect to this database yourself via JSON-RPC/XML-RPC with your own "
            "credentials, if you have any configured, to read the record and explore further than "
            "what is included below — read/exploration only, the hard limits above still apply."
        )
        return '\n'.join(lines)

    def _ai_agent_prompt_process_instructions(self):
        return (
            "# How this session works\n"
            "This session runs in the background — nobody is watching it live. Do as much as you "
            "reasonably can on your own (including using your own database access, see above) "
            "before stopping. If you need a decision from Armand, say so clearly in your final reply: "
            "he will answer in the same session from IArPol."
        )

    def _ai_agent_prompt_chatter_history(self, record):
        if not record or not hasattr(record, 'message_ids'):
            return ''
        lines = []
        # Du plus récent au plus ancien (l'id départage les messages postés dans la même seconde),
        # puis remis dans l'ordre chronologique pour la lecture.
        messages = record.message_ids.sorted(key=lambda m: (m.date or m.create_date, m.id), reverse=True)
        for message in messages:
            body = html2plaintext(message.body) if message.body else ''
            if not body:
                continue
            if len(body) > AI_AGENT_MESSAGE_MAX:
                body = body[:AI_AGENT_MESSAGE_MAX] + ' […]'
            author = message.author_id.display_name or message.email_from or 'System'
            lines.append(f"[{message.date}] {author}: {body}")
            if len(lines) == AI_AGENT_CHATTER_LIMIT:
                break
        if not lines:
            return ''
        return (
            f"# Recent chatter history (last {AI_AGENT_CHATTER_LIMIT} messages, oldest first)\n"
            + '\n'.join(reversed(lines))
        )
