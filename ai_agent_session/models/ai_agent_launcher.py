# -*- coding: utf-8 -*-
# Lancement d'une session sur le serveur IArPol : appel du webhook, puis note interne sur
# l'enregistrement pour garder l'historique. Odoo ne suit pas la session : c'est IArPol qui la
# surveille et rappelle /ai_agent_session/notify quand elle rend la main (note de fin).
import base64
import json
import logging
import re
import secrets
import time
import uuid

import requests
from markupsafe import Markup

from odoo import SUPERUSER_ID, _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import consteq, plaintext2html
from odoo.tools.misc import hmac

from .ai_selections import AI_AGENT_PERMISSION_DEFAULT, AI_AGENT_PERMISSION_SELECTION

_logger = logging.getLogger(__name__)
WEBHOOK_TIMEOUT = 15
CALLBACK_ROUTE = '/ai_agent_session/notify'
CALLBACK_SCOPE = 'ai_agent_session.notify'
NOTIFY_STATUSES = ('succeeded', 'failed', 'interrupted', 'needs')
EXCERPT_MAX = 1500
ERROR_MAX = 600
# Validité du jeton de retour : un peu plus que la surveillance d'IArPol (7 jours).
CALLBACK_TOKEN_DAYS = 8
SESSION_ID_RE = re.compile(r'^ses_[A-Za-z0-9]{1,80}$')


class AiAgentLauncher(models.AbstractModel):
    _name = 'ai.agent.launcher'
    _inherit = ['ai.agent.prompt.mixin']
    _description = 'AI Agent Launcher'

    @api.model
    def _ai_agent_webhook(self, user, method, path, payload=None):
        """Appel du webhook IArPol de `user`. Lève UserError si non configuré ou injoignable."""
        user = user.sudo()
        if not user.claude_webhook_url or not user.claude_webhook_token:
            raise UserError(_(
                "%(user)s has no AI Agent webhook configured (Preferences > AI Agent).",
                user=user.display_name,
            ))
        try:
            response = requests.request(
                method,
                f'{user.claude_webhook_url.rstrip("/")}{path}',
                json=payload,
                headers={'X-Webhook-Token': user.claude_webhook_token},
                timeout=WEBHOOK_TIMEOUT,
            )
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as exc:
            # Le corps de la réponse porte la raison du refus (ex. « prompt requis ») : sans lui,
            # l'utilisateur ne voit que « 400 Client Error ».
            detail = (getattr(exc.response, 'text', '') or '')[:300]
            _logger.warning("AI Agent webhook call failed (%s %s): %s %s", method, path, exc, detail)
            raise UserError(_("Could not reach the AI Agent webhook: %(error)s %(detail)s", error=exc, detail=detail)) from exc
        except (requests.RequestException, ValueError) as exc:
            _logger.warning("AI Agent webhook call failed (%s %s): %s", method, path, exc)
            raise UserError(_("Could not reach the AI Agent webhook: %s", exc)) from exc

    @api.model
    def _ai_agent_launch(self, record, request_text, user=None, label=None, model=None, permission=None):
        """Crée la session sur IArPol pour `record`, puis note le lancement dans son chatter.
        `model` est un code `provider/model` (ou vide pour le défaut du serveur)."""
        user = (user or self.env.user).sudo()
        if not user.claude_webhook_cwd:
            raise UserError(_("Set an AI Agent working directory in your preferences first."))
        record.with_user(user).check_access('read')
        title = (label or request_text.strip().splitlines()[0])[:80]
        permission = permission or AI_AGENT_PERMISSION_DEFAULT
        payload = {
            'cwd': user.claude_webhook_cwd,
            'prompt': self._ai_agent_build_prompt(record, request_text),
            'label': title,
            'model': model or None,
            'permission': permission,
            'idempotencyKey': f'odoo-ai-agent-{uuid.uuid4()}',
        }
        # Note de fin seulement si l'enregistrement a un chatter pour la recevoir.
        if hasattr(record, 'message_post'):
            payload['callbackUrl'] = f'{record.get_base_url().rstrip("/")}{CALLBACK_ROUTE}'
            payload['callbackToken'] = self._ai_agent_callback_token(record, user)
        data = self._ai_agent_webhook(user, 'POST', '/api/webhook/sessions', payload)
        self._ai_agent_post_note(record, data, title, request_text, model, permission)
        return data

    def _ai_agent_build_prompt(self, record, request_text):
        sections = [
            self._ai_agent_prompt_boundaries(),
            self._ai_agent_prompt_context(record),
            self._ai_agent_prompt_process_instructions(),
            self._ai_agent_prompt_chatter_history(record),
            "# User request (your main task)\n" + request_text.strip(),
        ]
        return '\n\n'.join(section for section in sections if section)

    def _ai_agent_post_note(self, record, data, title, request_text, model, permission):
        """Note interne : identifiant de session, modèle, permission et demande, pour l'historique."""
        if not hasattr(record, 'message_post'):
            return
        permission_label = dict(AI_AGENT_PERMISSION_SELECTION).get(permission, permission)
        model_label = model or _("server default")
        body = Markup("<p>🤖 %s</p><ul><li>%s <code>%s</code></li><li>%s %s</li><li>%s %s</li></ul>"
                      "<p>%s</p><blockquote>%s</blockquote>") % (
            _("AI Agent session launched: %s", title),
            _("Session:"), data.get('name', ''),
            _("Model:"), model_label,
            _("Permissions:"), permission_label,
            _("Request:"), request_text.strip(),
        )
        if data.get('openUrl'):
            body += Markup('<p><a href="%s">%s</a></p>') % (data['openUrl'], _("Open the session"))
        record.message_post(body=body, subtype_xmlid='mail.mt_note')

    # ------------------------------------------------------------------
    # Notification de fin de session (rappel d'IArPol)
    # ------------------------------------------------------------------

    @api.model
    def _ai_agent_callback_token(self, record, user):
        """Jeton de retour signé avec la clé secrète de la base : il désigne l'enregistrement et
        l'utilisateur à prévenir, sans rien stocker dans Odoo. Le nonce rend chaque jeton unique ;
        il expire après CALLBACK_TOKEN_DAYS jours."""
        expires = int(time.time()) + CALLBACK_TOKEN_DAYS * 86400
        payload = json.dumps([record._name, record.id, user.id, expires, secrets.token_hex(8)], separators=(',', ':'))
        data = base64.urlsafe_b64encode(payload.encode()).decode().rstrip('=')
        return f'{data}.{hmac(self.env(su=True), CALLBACK_SCOPE, data)}'

    @api.model
    def _ai_agent_check_callback_token(self, token):
        """(enregistrement, utilisateur) en sudo si la signature est valide, sinon None."""
        if not isinstance(token, str) or token.count('.') != 1:
            return None
        data, signature = token.split('.')
        expected = hmac(self.env(su=True), CALLBACK_SCOPE, data)
        if not consteq(signature.encode(), expected.encode()):
            return None
        try:
            model, res_id, uid, expires, _nonce = json.loads(base64.urlsafe_b64decode(data + '=' * (-len(data) % 4)))
        except (ValueError, TypeError):
            return None
        if model not in self.env or not isinstance(expires, int) or expires < time.time():
            return None
        return self.env[model].sudo().browse(res_id), self.env['res.users'].sudo().browse(uid)

    @api.model
    def _ai_agent_handle_notification(self, data):
        """Traite un rappel d'IArPol et renvoie le code HTTP de la réponse. 403 et 404 indiquent à
        IArPol d'arrêter la surveillance de la session."""
        if not isinstance(data, dict):
            return 400
        checked = self._ai_agent_check_callback_token(data.get('token'))
        if not checked:
            _logger.info("AI Agent notification refused: invalid token")
            return 403
        record, user = checked
        session_id = data.get('sessionId')
        if data.get('status') not in NOTIFY_STATUSES or not isinstance(session_id, str) or not SESSION_ID_RE.match(session_id):
            return 400
        if not record.exists():
            return 404
        if not user.exists() or not user.active:
            return 403
        try:
            record.with_user(user).check_access('read')
        except AccessError:
            return 403
        self._ai_agent_post_end_note(record, user, data)
        return 200

    def _ai_agent_post_end_note(self, record, user, data):
        """Note interne de fin, signée OdooBot, qui notifie l'utilisateur ayant lancé la session."""
        if not hasattr(record, 'message_post'):
            return
        body = self.with_context(lang=user.lang)._ai_agent_end_note_body(data)
        record.with_user(SUPERUSER_ID).message_post(
            body=body, subtype_xmlid='mail.mt_note',
            author_id=self.env.ref('base.partner_root').id,
            partner_ids=user.partner_id.ids,
        )

    def _ai_agent_end_note_body(self, data):
        title = data.get('title') if isinstance(data.get('title'), str) else ''
        headlines = {
            'succeeded': _("AI Agent session finished: %s", title),
            'failed': _("AI Agent session failed: %s", title),
            'interrupted': _("AI Agent session interrupted: %s", title),
            'needs': _("AI Agent session is waiting for your answer: %s", title),
        }
        body = Markup("<p>🤖 %s</p><ul><li>%s <code>%s</code></li></ul>") % (
            headlines[data['status']], _("Session:"), data['sessionId'],
        )
        # Paragraphes simples et non <blockquote> : Odoo replie les citations derrière « Read More »,
        # l'extrait (l'information utile de la note) serait masqué.
        error = data.get('error')
        if isinstance(error, str) and error.strip():
            body += Markup("<p><b>%s</b> %s</p>") % (_("Error:"), self._ai_agent_cut(error.strip(), ERROR_MAX))
        excerpt = data.get('excerpt')
        if isinstance(excerpt, str) and excerpt.strip():
            body += Markup("<p><b>%s</b></p>%s") % (
                _("Last reply:"), plaintext2html(self._ai_agent_cut(excerpt.strip(), EXCERPT_MAX)),
            )
        # Lien accepté seulement vers la page de cette session : la note est signée OdooBot, un lien
        # arbitraire en ferait un bon support d'hameçonnage.
        open_url = data.get('openUrl')
        if isinstance(open_url, str) and re.fullmatch(rf'https://[^/\s]+/open/{re.escape(data["sessionId"])}', open_url):
            body += Markup('<p><a href="%s">%s</a></p>') % (open_url, _("Open the session"))
        return body

    @staticmethod
    def _ai_agent_cut(text, limit):
        return text if len(text) <= limit else text[:limit] + '…'
