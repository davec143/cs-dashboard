"""Sign-in from the HitLights Command Center."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from qa import auth, sso
from qa.db import Store
from qa.web import create_app

KEY = 'k' * 40


def make_pass(key=KEY, **over):
    now = int(time.time())
    body = {'v': 1, 'sub': 'brix@hitlights.com', 'name': 'Brix', 'tool': 'cs-quality', 'admin': False,
            'iat': now, 'exp': now + 60, 'jti': secrets.token_urlsafe(9), **over}
    payload = base64.urlsafe_b64encode(json.dumps(body).encode()).rstrip(b'=').decode()
    sig = base64.urlsafe_b64encode(hmac.new(key.encode(), payload.encode(), hashlib.sha256).digest()).rstrip(b'=').decode()
    return payload + '.' + sig


class SsoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'sso.db')
        self.env = patch.dict(os.environ, {'SSO_SECRET': KEY})
        self.env.start()
        self.client = create_app(self.store, testing=True).test_client()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def session_email(self):
        return self.client.get('/api/session').get_json()['email']

    def test_valid_pass_signs_in_and_creates_viewer_once(self):
        r = self.client.get('/sso?token=' + make_pass())
        self.assertEqual(r.status_code, 200)
        self.assertIn('qa_session=', r.headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', r.headers['Set-Cookie'])
        self.assertEqual(self.session_email(), 'brix@hitlights.com')
        users = {u['email']: u for u in auth.list_users(self.store)}
        self.assertEqual(users['brix@hitlights.com']['role'], 'viewer')

    def test_admin_from_command_center_becomes_admin_only_when_new(self):
        self.client.get('/sso?token=' + make_pass(sub='joe@hitlights.com', admin=True))
        users = {u['email']: u for u in auth.list_users(self.store)}
        self.assertEqual(users['joe@hitlights.com']['role'], 'admin')
        auth.create_user(self.store, 'v@hitlights.com', 'x', 'viewer')
        self.client.get('/sso?token=' + make_pass(sub='v@hitlights.com', admin=True))
        users = {u['email']: u for u in auth.list_users(self.store)}
        self.assertEqual(users['v@hitlights.com']['role'], 'viewer', 'existing role is kept')

    def test_pass_works_once(self):
        token = make_pass()
        self.client.get('/sso?token=' + token)
        fresh = create_app(self.store, testing=True).test_client()
        r = fresh.get('/sso?token=' + token)
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('Set-Cookie', r.headers)

    def test_bad_passes_fall_back_to_sign_in(self):
        for token in [make_pass(tool='meta-ads'), make_pass(exp=int(time.time()) - 5), make_pass(key='z' * 40), 'junk', '']:
            r = self.client.get('/sso?token=' + token)
            self.assertEqual(r.status_code, 302)
            self.assertNotIn('Set-Cookie', r.headers)

    def test_disabled_account_stays_locked_out(self):
        auth.create_user(self.store, 'gone@hitlights.com', 'x', 'viewer')
        with self.store.connect() as conn:
            conn.execute('UPDATE users SET enabled=0 WHERE email=?', ('gone@hitlights.com',))
        r = self.client.get('/sso?token=' + make_pass(sub='gone@hitlights.com'))
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('Set-Cookie', r.headers)

    def test_without_secret_route_is_inert(self):
        with patch.dict(os.environ, {'SSO_SECRET': ''}):
            r = self.client.get('/sso?token=' + make_pass())
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('Set-Cookie', r.headers)
