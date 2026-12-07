"""Tests for Google OAuth login flow and require_user session dependency."""

from unittest.mock import AsyncMock, patch

import httpx
import pytest
from authlib.integrations.base_client import MismatchingStateError, OAuthError
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient
from itsdangerous import URLSafeSerializer
from starlette.middleware.sessions import SessionMiddleware

from familylink_server.auth.oauth import require_user
from familylink_server.auth.oauth import router as auth_router
from familylink_server.config import settings


@pytest.fixture
def app():
    """Create a FastAPI test app with the auth router and a protected route."""
    application = FastAPI()
    application.add_middleware(SessionMiddleware, secret_key=settings.secret_key)
    application.include_router(auth_router)

    @application.get('/protected')
    async def protected(email: str = require_user):  # type: ignore[assignment]
        return {'email': email}

    return application


@pytest.fixture
def client(app):
    """Return a TestClient for the test app."""
    return TestClient(app, raise_server_exceptions=True)


def _make_session_cookie(email: str) -> str:
    s = URLSafeSerializer(settings.secret_key, salt='fl-session')
    return s.dumps({'email': email})


def test_protected_route_rejects_no_cookie(client):
    """A request without a session cookie must be rejected with 401."""
    resp = client.get('/protected')
    assert resp.status_code == 401


def test_protected_route_accepts_valid_cookie(client):
    """A request with a valid signed cookie for the owner email must succeed."""
    cookie = _make_session_cookie(settings.familylink_google_email)
    resp = client.get('/protected', cookies={'fl_session': cookie})
    assert resp.status_code == 200
    assert resp.json()['email'] == settings.familylink_google_email


def test_protected_route_rejects_wrong_email(client):
    """A valid cookie for a different email must be rejected with 403."""
    cookie = _make_session_cookie('intruder@gmail.com')
    resp = client.get('/protected', cookies={'fl_session': cookie})
    assert resp.status_code == 403


def test_protected_route_accepts_extra_email(client, monkeypatch):
    """A cookie for an email in FAMILYLINK_EXTRA_EMAILS must be accepted."""
    monkeypatch.setattr(settings, 'familylink_extra_emails', 'Second@gmail.com, x@y.z')
    cookie = _make_session_cookie('second@gmail.com')
    resp = client.get('/protected', cookies={'fl_session': cookie})
    assert resp.status_code == 200


def test_protected_route_email_match_is_case_insensitive(client):
    """Primary email must match regardless of case."""
    cookie = _make_session_cookie(settings.familylink_google_email.upper())
    resp = client.get('/protected', cookies={'fl_session': cookie})
    assert resp.status_code == 200


def test_callback_rejects_unlisted_email(client):
    """OAuth callback must 403 for an email outside the allowlist."""
    token = {'userinfo': {'email': 'intruder@gmail.com'}}
    with patch(
        'familylink_server.auth.oauth._oauth.google.authorize_access_token',
        new=AsyncMock(return_value=token),
    ):
        resp = client.get('/auth/callback', follow_redirects=False)
    assert resp.status_code == 403


def test_callback_accepts_extra_email(client, monkeypatch):
    """OAuth callback must set the session cookie for an extra allowed email."""
    monkeypatch.setattr(settings, 'familylink_extra_emails', 'second@gmail.com')
    token = {'userinfo': {'email': 'second@gmail.com'}}
    with patch(
        'familylink_server.auth.oauth._oauth.google.authorize_access_token',
        new=AsyncMock(return_value=token),
    ):
        resp = client.get('/auth/callback', follow_redirects=False)
    assert resp.status_code in (302, 307)
    assert 'fl_session' in resp.headers.get('set-cookie', '')


@pytest.mark.parametrize(
    ('error', 'status'),
    [
        (OAuthError(error='invalid_grant'), 400),
        (MismatchingStateError(), 400),
        (httpx.ConnectTimeout('timed out'), 502),
    ],
)
def test_callback_failure_offers_retry(client, error, status):
    """A failed token exchange must render a retry page, not a 500."""
    with patch(
        'familylink_server.auth.oauth._oauth.google.authorize_access_token',
        new=AsyncMock(side_effect=error),
    ):
        resp = client.get('/auth/callback', follow_redirects=False)
    assert resp.status_code == status
    assert 'href="/auth/login"' in resp.text
    assert 'fl_session' not in resp.headers.get('set-cookie', '')


def test_auth_login_redirects_to_google(client):
    """GET /auth/login must redirect to accounts.google.com."""
    mock_redirect = RedirectResponse(
        url='https://accounts.google.com/o/oauth2/auth?response_type=code&client_id=test',
        status_code=302,
    )
    with patch(
        'familylink_server.auth.oauth._oauth.google.authorize_redirect',
        new=AsyncMock(return_value=mock_redirect),
    ):
        resp = client.get('/auth/login', follow_redirects=False)
    assert resp.status_code in (302, 307)
    assert 'accounts.google.com' in resp.headers.get('location', '')


def test_auth_logout_clears_cookie(client):
    """GET /auth/logout must redirect and clear the fl_session cookie."""
    cookie = _make_session_cookie(settings.familylink_google_email)
    resp = client.get(
        '/auth/logout', cookies={'fl_session': cookie}, follow_redirects=False
    )
    assert resp.status_code in (302, 307)
    assert resp.cookies.get('fl_session') == '' or 'fl_session' not in resp.cookies
