# -*- coding: utf-8 -*-
# Rappel d'IArPol quand une session lancée depuis Odoo rend la main. Pas d'authentification Odoo :
# c'est le jeton signé reçu au lancement qui désigne l'enregistrement et l'utilisateur.
import json

from odoo import http
from odoo.http import request


class AiAgentNotifyController(http.Controller):

    @http.route('/ai_agent_session/notify', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def ai_agent_notify(self, **kwargs):
        try:
            data = json.loads(request.httprequest.get_data(as_text=True) or 'null')
        except ValueError:
            data = None
        status = request.env['ai.agent.launcher'].sudo()._ai_agent_handle_notification(data)
        return request.make_json_response({'ok': status == 200}, status=status)
