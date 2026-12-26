import base64
import json
import logging
from email.utils import formataddr, parseaddr
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend

from .models import GmailAccountConnection, GmailOAuthClientConfiguration


logger = logging.getLogger(__name__)


def _fernet():
    key = settings.GMAIL_TOKEN_ENCRYPTION_KEY
    if not key:
        raise ImproperlyConfigured('Set GMAIL_TOKEN_ENCRYPTION_KEY to enable Gmail linking.')
    try:
        return Fernet(key.encode('ascii'))
    except (ValueError, UnicodeEncodeError) as error:
        raise ImproperlyConfigured('GMAIL_TOKEN_ENCRYPTION_KEY must be a valid Fernet key.') from error


def encrypt_secret(value):
    return _fernet().encrypt(value.encode('utf-8')).decode('ascii')


def decrypt_secret(value):
    try:
        return _fernet().decrypt(value.encode('ascii')).decode('utf-8')
    except (InvalidToken, UnicodeEncodeError) as error:
        raise ImproperlyConfigured('Stored Gmail credentials cannot be decrypted; check GMAIL_TOKEN_ENCRYPTION_KEY.') from error


def encrypt_refresh_token(token):
    return encrypt_secret(token)


def decrypt_refresh_token(token):
    return decrypt_secret(token)


def get_oauth_client_credentials():
    client_id = settings.GMAIL_OAUTH_CLIENT_ID
    client_secret = settings.GMAIL_OAUTH_CLIENT_SECRET
    if client_id or client_secret:
        if not client_id or not client_secret:
            raise ImproperlyConfigured('Set both Gmail OAuth client environment variables, or clear both to use the uploaded client file.')
        return client_id, client_secret

    configuration = GmailOAuthClientConfiguration.objects.filter(pk=1).first()
    if configuration is None:
        return None
    try:
        credentials = json.loads(decrypt_secret(configuration.encrypted_credentials))
    except (TypeError, ValueError) as error:
        raise ImproperlyConfigured('The stored Gmail OAuth client file is invalid. Upload it again.') from error
    if not isinstance(credentials, dict):
        raise ImproperlyConfigured('The stored Gmail OAuth client file is invalid. Upload it again.')
    client_id = credentials.get('client_id')
    client_secret = credentials.get('client_secret')
    if not client_id or not client_secret:
        raise ImproperlyConfigured('The stored Gmail OAuth client file is incomplete. Upload it again.')
    return client_id, client_secret


def _post_form(url, values):
    request = Request(
        url,
        data=urlencode(values).encode('utf-8'),
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, ValueError) as error:
        raise RuntimeError('Google OAuth request failed. Check Gmail connection and OAuth configuration.') from error


def exchange_authorization_code(code, redirect_uri, code_verifier):
    credentials = get_oauth_client_credentials()
    if credentials is None:
        raise ImproperlyConfigured('Upload a Google OAuth Web client JSON file in portal Email Settings first.')
    client_id, client_secret = credentials
    return _post_form('https://oauth2.googleapis.com/token', {
        'code': code,
        'client_id': client_id,
        'client_secret': client_secret,
        'redirect_uri': redirect_uri,
        'grant_type': 'authorization_code',
        'code_verifier': code_verifier,
    })


def get_google_email(access_token):
    request = Request(
        'https://www.googleapis.com/oauth2/v2/userinfo',
        headers={'Authorization': f'Bearer {access_token}'},
    )
    try:
        with urlopen(request, timeout=20) as response:
            profile = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, ValueError) as error:
        raise RuntimeError('Google account details could not be verified.') from error
    email = profile.get('email')
    if not email or not profile.get('verified_email'):
        raise RuntimeError('Google did not confirm a verified email address for this account.')
    return email


class GmailAPIEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        messages = list(email_messages)
        if not messages:
            return 0

        connection = GmailAccountConnection.objects.filter(pk=1).first()
        if connection is None:
            raise ImproperlyConfigured('Connect a Gmail account from portal Email Settings before sending email.')
        credentials = get_oauth_client_credentials()
        if credentials is None:
            raise ImproperlyConfigured('Upload a Google OAuth Web client JSON file in portal Email Settings.')
        client_id, client_secret = credentials

        refresh_token = decrypt_refresh_token(connection.encrypted_refresh_token)
        tokens = _post_form('https://oauth2.googleapis.com/token', {
            'client_id': client_id,
            'client_secret': client_secret,
            'refresh_token': refresh_token,
            'grant_type': 'refresh_token',
        })
        access_token = tokens.get('access_token')
        if not access_token:
            raise RuntimeError('Google did not return an access token. Reconnect Gmail in portal settings.')

        sent = 0
        display_name = parseaddr(settings.DEFAULT_FROM_EMAIL)[0] or 'PyData Kampala'
        for message in messages:
            message.from_email = formataddr((display_name, connection.email))
            raw_message = base64.urlsafe_b64encode(message.message().as_bytes()).decode('ascii').rstrip('=')
            request = Request(
                'https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
                data=json.dumps({'raw': raw_message}).encode('utf-8'),
                headers={
                    'Authorization': f'Bearer {access_token}',
                    'Content-Type': 'application/json',
                },
                method='POST',
            )
            try:
                with urlopen(request, timeout=20) as response:
                    response.read()
                sent += 1
            except (HTTPError, URLError, TimeoutError, ValueError) as error:
                logger.exception('Gmail API could not send an email.')
                raise RuntimeError('Gmail could not send the message. Check the linked account and Gmail API access.') from error
        return sent
