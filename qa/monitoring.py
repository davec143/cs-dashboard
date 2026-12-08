"""Error reporting to Sentry. Does nothing unless SENTRY_DSN is set.

This app handles call transcripts and customer details, so reports carry only
the error type, the code location and the request path: no request bodies,
headers, cookies, local variables or exception messages.
"""
import os

_enabled = False


def _scrub(event, hint):
    for exc in (event.get('exception') or {}).get('values') or []:
        exc['value'] = ''
    request = event.get('request')
    if request:
        event['request'] = {'method': request.get('method'), 'url': (request.get('url') or '').split('?')[0]}
    event.pop('extra', None)
    event.pop('user', None)
    return event


def init(service):
    """Start reporting for this process. service names it in Sentry (dashboard, worker)."""
    global _enabled
    dsn = os.environ.get('SENTRY_DSN')
    if not dsn or _enabled:
        return _enabled
    try:
        import sentry_sdk
        from sentry_sdk.integrations.logging import LoggingIntegration
    except ImportError:
        return False
    sentry_sdk.init(
        dsn=dsn,
        environment=os.environ.get('SENTRY_ENVIRONMENT') or os.environ.get('RAILWAY_ENVIRONMENT_NAME') or 'production',
        release=os.environ.get('RAILWAY_GIT_COMMIT_SHA') or None,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size='never',
        traces_sample_rate=0,
        # Errors are reported once, from the code; log lines stay breadcrumbs only.
        integrations=[LoggingIntegration(event_level=None)],
        before_send=_scrub,
        before_breadcrumb=lambda crumb, hint: None if crumb.get('category') in ('httplib', 'query') else crumb,
    )
    sentry_sdk.set_tag('service', service)
    _enabled = True
    if os.environ.get('SENTRY_TEST_ON_BOOT'):
        sentry_sdk.capture_exception(RuntimeError('Sentry test error from the CS dashboard (safe to ignore)'))
    return True


def report(exc):
    """Report a handled exception, if reporting is on."""
    if not _enabled:
        return
    import sentry_sdk
    sentry_sdk.capture_exception(exc)
