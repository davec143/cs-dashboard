"""Sign-in passes from the HitLights Command Center (single sign-on).

The Command Center sends a signed-in person to GET /sso?token=<pass>, where
    pass = base64url(JSON payload) + "." + base64url(HMAC-SHA256(SSO_SECRET, payload))
    payload = {v: 1, sub: email, name, tool: "cs-quality", admin, iat, exp, jti}
A pass is valid for 60 seconds, for this tool only, and once (auth.sso_login).
Without SSO_SECRET (32+ characters) the route does nothing and password sign-in
is the only way in, as before."""
import base64
import hashlib
import hmac
import json
import os
import time

TOOL = 'cs-quality'


def secret():
    value = os.environ.get('SSO_SECRET', '')
    return value if len(value) >= 32 else ''


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def verify_pass(token, key, tool=TOOL, now=None):
    """Return the payload of a valid pass, else None. Never raises."""
    try:
        token = str(token or '')
        dot = token.find('.')
        if not key or dot < 1 or len(token) > 2000:
            return None
        payload = token[:dot]
        expected = _b64(hmac.new(key.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, token[dot + 1:]):
            return None
        p = json.loads(_unb64(payload))
        now = int(now if now is not None else time.time())
        if not isinstance(p, dict) or p.get('v') != 1 or p.get('tool') != tool:
            return None
        if not isinstance(p.get('sub'), str) or '@' not in p['sub'] or not p.get('jti'):
            return None
        if not isinstance(p.get('exp'), (int, float)) or p['exp'] < now or p.get('iat', 0) > now + 5:
            return None
        return p
    except Exception:
        return None
