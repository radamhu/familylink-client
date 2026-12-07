"""Google OAuth 2.0 login flow and session cookie dependency."""

import logging

import httpx
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from itsdangerous import BadSignature, URLSafeSerializer

from familylink_server.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/auth', tags=['auth'])

_oauth = OAuth()
_oauth.register(
    name='google',
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'},
)

_signer = URLSafeSerializer(settings.secret_key, salt='fl-session')
_COOKIE_NAME = 'fl_session'


def _is_allowed(email: str) -> bool:
    return email.strip().lower() in settings.allowed_emails


def _make_session(email: str) -> str:
    return _signer.dumps({'email': email})


def _read_session(token: str) -> dict | None:
    try:
        return _signer.loads(token)
    except BadSignature:
        return None


async def _require_user(fl_session: str | None = Cookie(default=None)) -> str:
    """FastAPI dependency — returns authenticated user email or raises HTTP 401/403."""
    if not fl_session:
        raise HTTPException(status_code=401, detail='Not authenticated')
    payload = _read_session(fl_session)
    if payload is None:
        raise HTTPException(status_code=401, detail='Invalid session')
    email = payload.get('email', '')
    if not _is_allowed(email):
        raise HTTPException(status_code=403, detail='Access denied')
    return email


# Expose as a Depends instance so it can be used directly as a default value:
#   async def route(email: str = require_user): ...
require_user = Depends(_require_user)


@router.get('/login')
async def login(request: Request) -> RedirectResponse:
    """Redirect the browser to Google's OAuth 2.0 authorization page."""
    redirect_uri = str(request.url_for('auth_callback'))
    return await _oauth.google.authorize_redirect(request, redirect_uri)


def _login_failed(message: str, status_code: int) -> HTMLResponse:
    # A link, not a redirect: a persistent failure would otherwise loop via Google.
    return HTMLResponse(
        f'<!doctype html><title>Sign-in failed</title><p>{message}</p>'
        '<p><a href="/auth/login">Sign in again</a></p>',
        status_code=status_code,
    )


@router.get('/callback', name='auth_callback', response_model=None)
async def callback(request: Request) -> RedirectResponse | HTMLResponse:
    """Handle the OAuth 2.0 callback, set the session cookie, and redirect home."""
    try:
        token = await _oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        logger.warning('OAuth login rejected: %s', exc)
        return _login_failed('The sign-in link expired or was already used.', 400)
    except httpx.HTTPError as exc:
        logger.error('OAuth login could not reach Google: %r', exc)
        return _login_failed('The server could not reach Google.', 502)
    user_info = token.get('userinfo') or {}
    email = user_info.get('email', '')
    if not _is_allowed(email):
        raise HTTPException(status_code=403, detail='Access denied')
    response = RedirectResponse(url='/')
    response.set_cookie(
        _COOKIE_NAME,
        _make_session(email),
        httponly=True,
        secure=not settings.debug,
        samesite='lax',
        max_age=60 * 60 * 24 * 30,  # 30 days
    )
    return response


@router.get('/logout')
async def logout() -> RedirectResponse:
    """Clear the session cookie and redirect to the login page."""
    response = RedirectResponse(url='/auth/login')
    response.delete_cookie(
        _COOKIE_NAME, httponly=True, secure=not settings.debug, samesite='lax'
    )
    return response
