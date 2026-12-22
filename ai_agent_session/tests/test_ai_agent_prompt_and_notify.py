# -*- coding: utf-8 -*-
import json
from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

LAUNCHER_REQUEST = 'odoo.addons.ai_agent_session.models.ai_agent_launcher.requests.request'
LAUNCHER_TIME = 'odoo.addons.ai_agent_session.models.ai_agent_launcher.time.time'


def _response(data):
    response = MagicMock()
    response.json.return_value = data
    return response


class AiAgentCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agent_user = new_test_user(
            cls.env, login='ai_agent_tester', groups='base.group_user,base.group_partner_manager', name='Agent Tester',
            notification_type='inbox',
        )
        cls.agent_user.sudo().write({
            'claude_webhook_url': 'https://webhook.example.com',
            'claude_webhook_token': 'tok',
            'claude_webhook_cwd': '/work',
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Prompt Target'})
        cls.launcher = cls.env['ai.agent.launcher']

    def _launch(self, **wizard_values):
        wizard = self.env['ai.agent.session.wizard'].with_user(self.agent_user).create({
            'res_model': 'res.partner',
            'res_id': self.partner.id,
            'request': 'Check this contact',
            **wizard_values,
        })
        with patch(LAUNCHER_REQUEST) as request_mock:
            request_mock.return_value = _response({
                'name': 'ses_prompt0001', 'openUrl': 'https://iarpol.example/open/ses_prompt0001',
            })
            wizard.action_launch()
        return request_mock.call_args.kwargs['json']


@tagged('post_install', '-at_install')
class TestAiAgentPrompt(AiAgentCase):

    def test_prompt_has_no_record_json(self):
        # En superutilisateur : la lecture de la fiche réussit, l'absence de JSON n'est pas due aux droits.
        prompt = self.launcher.sudo()._ai_agent_build_prompt(self.partner.sudo(), 'Check this contact')
        self.assertNotIn('Full record data', prompt)
        self.assertNotIn('```json', prompt)

    def test_prompt_keeps_only_last_five_chatter_messages(self):
        for i in range(1, 8):
            self.partner.message_post(body=f'marker-{i:02d}', subtype_xmlid='mail.mt_note')
        prompt = self._launch()['prompt']
        self.assertNotIn('marker-01', prompt)
        self.assertNotIn('marker-02', prompt)
        for i in range(3, 8):
            self.assertIn(f'marker-{i:02d}', prompt)
        self.assertLess(prompt.index('marker-03'), prompt.index('marker-07'))

    def test_prompt_still_names_the_record(self):
        prompt = self._launch()['prompt']
        self.assertIn(f'res.partner #{self.partner.id}', prompt)
        self.assertIn('Prompt Target', prompt)

    def test_wizard_title_defaults_to_record_name(self):
        wizard = self.env['ai.agent.session.wizard'].create({
            'res_model': 'res.partner', 'res_id': self.partner.id, 'request': 'Ping',
        })
        self.assertEqual(wizard.summary, 'Prompt Target')
        self.assertEqual(self._launch()['label'], 'Prompt Target')

    def test_wizard_title_from_context_defaults(self):
        wizard = self.env['ai.agent.session.wizard'].with_context(
            default_res_model='res.partner', default_res_id=self.partner.id,
        ).new({})
        self.assertEqual(wizard.summary, 'Prompt Target')

    def test_wizard_title_typed_by_user_is_kept(self):
        self.assertEqual(self._launch(summary='My title')['label'], 'My title')

    def test_long_chatter_message_is_cut(self):
        self.partner.message_post(body='y' * 30000, subtype_xmlid='mail.mt_note')
        prompt = self._launch()['prompt']
        self.assertNotIn('y' * 2600, prompt)
        self.assertIn('y' * 2400, prompt)
        self.assertLess(len(prompt), 20000)

    def test_webhook_error_text_is_shown_to_the_user(self):
        wizard = self.env['ai.agent.session.wizard'].with_user(self.agent_user).create({
            'res_model': 'res.partner', 'res_id': self.partner.id, 'request': 'Ping',
        })
        reply = _response({})
        reply.raise_for_status.side_effect = requests.HTTPError(
            '400 Client Error', response=MagicMock(text='{"error":"prompt requis"}'),
        )
        with patch(LAUNCHER_REQUEST, return_value=reply):
            with self.assertRaises(UserError) as caught:
                wizard.action_launch()
        self.assertIn('prompt requis', str(caught.exception))

    def test_no_callback_for_record_without_chatter(self):
        country = self.env.ref('base.fr')
        wizard = self.env['ai.agent.session.wizard'].with_user(self.agent_user).create({
            'res_model': 'res.country', 'res_id': country.id, 'request': 'Ping',
        })
        with patch(LAUNCHER_REQUEST) as request_mock:
            request_mock.return_value = _response({'name': 'ses_country001'})
            wizard.action_launch()
        payload = request_mock.call_args.kwargs['json']
        self.assertNotIn('callbackUrl', payload)
        self.assertNotIn('callbackToken', payload)


@tagged('post_install', '-at_install')
class TestAiAgentNotify(AiAgentCase):

    def _token(self, record=None, user=None):
        return self.launcher._ai_agent_callback_token(record or self.partner, user or self.agent_user)

    def _end_notes(self):
        return self.partner.message_ids.filtered(lambda m: 'ses_end0001' in (m.body or ''))

    def _notify(self, **values):
        data = {
            'token': self._token(),
            'sessionId': 'ses_end0001',
            'status': 'succeeded',
            'title': 'Prompt Target',
            'excerpt': 'All done.',
            'openUrl': 'https://iarpol.example/open/ses_end0001',
            **values,
        }
        return self.launcher.sudo()._ai_agent_handle_notification(data)

    def test_launch_sends_callback_url_and_token(self):
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://odoo.example.com')
        payload = self._launch()
        self.assertEqual(payload['callbackUrl'], 'https://odoo.example.com/ai_agent_session/notify')
        record, user = self.launcher._ai_agent_check_callback_token(payload['callbackToken'])
        self.assertEqual(record, self.partner)
        self.assertEqual(user, self.agent_user)

    def test_tampered_token_is_rejected(self):
        token = self._token()
        data, signature = token.split('.')
        altered = signature[:-1] + ('1' if signature[-1] == '0' else '0')
        self.assertIsNone(self.launcher._ai_agent_check_callback_token(f'{data}.{altered}'))
        other = self.env['res.partner'].create({'name': 'Other'})
        other_data = self._token(record=other).split('.')[0]
        self.assertIsNone(self.launcher._ai_agent_check_callback_token(f'{other_data}.{signature}'))
        self.assertIsNone(self.launcher._ai_agent_check_callback_token('garbage'))
        self.assertIsNone(self.launcher._ai_agent_check_callback_token(None))

    def test_finished_session_posts_note_notifying_the_user(self):
        self.assertEqual(self._notify(), 200)
        note = self._end_notes()
        self.assertEqual(len(note), 1)
        self.assertTrue(note.subtype_id.internal)
        self.assertIn('finished', note.body)
        self.assertIn('All done.', note.body)
        # Pas de <blockquote> : Odoo replie les citations derrière « Read More », l'extrait serait masqué.
        self.assertNotIn('<blockquote', note.body)
        self.assertIn('https://iarpol.example/open/ses_end0001', note.body)
        self.assertIn(self.agent_user.partner_id, note.partner_ids)
        self.assertEqual(note.author_id, self.env.ref('base.partner_root'))
        self.assertEqual(note.create_uid, self.env.ref('base.user_root'))
        notified = self.env['mail.notification'].search([
            ('mail_message_id', '=', note.id), ('res_partner_id', '=', self.agent_user.partner_id.id),
        ])
        self.assertEqual(notified.notification_type, 'inbox')

    def test_failed_session_shows_error(self):
        self._notify(status='failed', excerpt='', error='Quota exceeded')
        note = self._end_notes()
        self.assertIn('failed', note.body)
        self.assertIn('Quota exceeded', note.body)

    def test_waiting_session_asks_for_answer(self):
        self._notify(status='needs', excerpt='')
        self.assertIn('waiting for your answer', self._end_notes().body)

    def test_excerpt_is_escaped_and_truncated(self):
        self._notify(excerpt='<script>alert(1)</script>' + 'x' * 3000)
        body = self._end_notes().body
        self.assertNotIn('<script>', body)
        self.assertIn('&lt;script&gt;', body)
        self.assertNotIn('x' * 1600, body)
        self.assertIn('x' * 1000, body)

    def test_invalid_token_is_refused(self):
        self.assertEqual(self._notify(token='bad.token'), 403)
        self.assertFalse(self._end_notes())

    def test_unknown_status_is_refused(self):
        self.assertEqual(self._notify(status='exploded'), 400)
        self.assertFalse(self._end_notes())

    def test_expired_token_is_refused(self):
        with patch(LAUNCHER_TIME, return_value=1_000_000):
            old_token = self._token()
        self.assertIsNone(self.launcher._ai_agent_check_callback_token(old_token))
        self.assertEqual(self._notify(token=old_token), 403)

    def test_inactive_user_is_refused(self):
        token = self._token()
        self.agent_user.active = False
        self.assertEqual(self._notify(token=token), 403)
        self.assertFalse(self._end_notes())

    def test_user_without_read_access_is_refused(self):
        portal = new_test_user(self.env, login='ai_agent_portal', groups='base.group_portal')
        self.assertEqual(self._notify(token=self._token(user=portal)), 403)
        self.assertFalse(self._end_notes())

    def test_open_url_must_be_the_session_page(self):
        self._notify(openUrl='javascript:alert(1)', sessionId='ses_end0001')
        self._notify(openUrl='https://phishing.example/login', sessionId='ses_end0001')
        for note in self._end_notes():
            self.assertNotIn('javascript:', note.body)
            self.assertNotIn('phishing.example', note.body)
            self.assertNotIn('Open the session', note.body)

    def test_deleted_record_returns_404(self):
        doomed = self.env['res.partner'].create({'name': 'Doomed'})
        token = self._token(record=doomed)
        doomed.unlink()
        self.assertEqual(self._notify(token=token), 404)


@tagged('post_install', '-at_install')
class TestAiAgentNotifyRoute(HttpCase):

    def _post(self, data):
        return self.url_open(
            '/ai_agent_session/notify', data=json.dumps(data),
            headers={'Content-Type': 'application/json'},
        )

    def test_route_posts_note_with_valid_token(self):
        user = new_test_user(self.env, login='ai_agent_route', groups='base.group_user')
        partner = self.env['res.partner'].create({'name': 'Route Target'})
        token = self.env['ai.agent.launcher']._ai_agent_callback_token(partner, user)
        response = self._post({'token': token, 'sessionId': 'ses_route0001', 'status': 'succeeded', 'excerpt': 'ok'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(partner.message_ids.filtered(lambda m: 'ses_route0001' in (m.body or '')))

    def test_route_refuses_invalid_token(self):
        response = self._post({'token': 'x.y', 'sessionId': 'ses_route0002', 'status': 'succeeded'})
        self.assertEqual(response.status_code, 403)

    def test_route_refuses_oversized_body(self):
        response = self._post({'token': 'x.y', 'sessionId': 'ses_route0003', 'status': 'succeeded', 'excerpt': 'z' * 70000})
        self.assertEqual(response.status_code, 413)

    def test_route_refuses_non_json(self):
        response = self.url_open('/ai_agent_session/notify', data='not json', headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 400)
