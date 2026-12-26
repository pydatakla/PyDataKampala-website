import json
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from .email_backend import decrypt_secret, encrypt_secret
from .models import MeetupAccountConnection


class MeetupAPIError(Exception):
    pass


MEETUP_AUTHORIZATION_URL = 'https://secure.meetup.com/oauth2/authorize'
MEETUP_TOKEN_URL = 'https://secure.meetup.com/oauth2/access'


UPCOMING_EVENTS_QUERY = """
query UpcomingGroupEvents($urlname: ID!) {
  groupByUrlname(urlname: $urlname) {
    events(input: {first: 12, filter: {status: "UPCOMING"}}) {
      edges {
        node {
          title
          eventUrl
          dateTime
          description
        }
      }
    }
  }
}
"""


def get_meetup_client_credentials():
    client_id = settings.MEETUP_OAUTH_CLIENT_ID
    client_secret = settings.MEETUP_OAUTH_CLIENT_SECRET
    if not client_id or not client_secret:
        return None
    return client_id, client_secret


def build_authorization_url(redirect_uri, state):
    credentials = get_meetup_client_credentials()
    if credentials is None:
        raise MeetupAPIError('Configure Meetup OAuth client credentials before connecting.')
    return MEETUP_AUTHORIZATION_URL + '?' + urlencode({
        'client_id': credentials[0],
        'response_type': 'code',
        'redirect_uri': redirect_uri,
        'scope': 'basic',
        'state': state,
    })


def _request_token(fields):
    request = Request(
        MEETUP_TOKEN_URL,
        data=urlencode(fields).encode('ascii'),
        headers={
            'Accept': 'application/json',
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        method='POST',
    )
    try:
        with urlopen(request, timeout=8) as response:
            token_data = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MeetupAPIError('Meetup OAuth token request failed.') from error
    if not isinstance(token_data, dict) or not isinstance(token_data.get('access_token'), str):
        raise MeetupAPIError('Meetup returned an invalid OAuth token response.')
    expires_in = token_data.get('expires_in')
    if isinstance(expires_in, (int, float)) and expires_in > 0:
        token_data['expires_at'] = timezone.now().timestamp() + expires_in
    return token_data


def exchange_authorization_code(code, redirect_uri):
    credentials = get_meetup_client_credentials()
    if credentials is None:
        raise MeetupAPIError('Configure Meetup OAuth client credentials before connecting.')
    if not code:
        raise MeetupAPIError('Meetup did not return an authorization code.')
    return _request_token({
        'client_id': credentials[0],
        'client_secret': credentials[1],
        'code': code,
        'redirect_uri': redirect_uri,
        'grant_type': 'authorization_code',
        'include_client_id': 'true',
    })


def _get_access_token():
    connection = MeetupAccountConnection.objects.filter(pk=1).first()
    if connection is None:
        return settings.MEETUP_API_TOKEN

    try:
        token_data = json.loads(decrypt_secret(connection.encrypted_token_data))
    except (ImproperlyConfigured, json.JSONDecodeError, TypeError) as error:
        raise MeetupAPIError('The stored Meetup connection cannot be read. Reconnect Meetup.') from error
    if not isinstance(token_data, dict):
        raise MeetupAPIError('The stored Meetup connection is invalid. Reconnect Meetup.')

    access_token = token_data.get('access_token')
    if not isinstance(access_token, str) or not access_token:
        raise MeetupAPIError('The stored Meetup connection is invalid. Reconnect Meetup.')

    expires_at = token_data.get('expires_at')
    if isinstance(expires_at, (int, float)) and timezone.now().timestamp() >= expires_at - 60:
        refresh_token = token_data.get('refresh_token')
        credentials = get_meetup_client_credentials()
        if not refresh_token or credentials is None:
            raise MeetupAPIError('The Meetup access token expired. Reconnect Meetup.')
        refreshed = _request_token({
            'client_id': credentials[0],
            'client_secret': credentials[1],
            'refresh_token': refresh_token,
            'grant_type': 'refresh_token',
            'include_client_id': 'true',
        })
        if not refreshed.get('refresh_token'):
            refreshed['refresh_token'] = refresh_token
        token_data.pop('expires_at', None)
        token_data.update(refreshed)
        try:
            connection.encrypted_token_data = encrypt_secret(json.dumps(token_data))
            connection.save(update_fields=('encrypted_token_data',))
        except ImproperlyConfigured as error:
            raise MeetupAPIError('The Meetup token encryption key is not configured.') from error
        access_token = token_data['access_token']

    return access_token


def is_configured():
    return bool(settings.MEETUP_API_TOKEN) or MeetupAccountConnection.objects.filter(pk=1).exists()


def get_upcoming_events():
    access_token = _get_access_token()
    if not access_token:
        raise MeetupAPIError('No Meetup account is connected.')
    request = Request(
        settings.MEETUP_API_URL,
        data=json.dumps({
            'query': UPCOMING_EVENTS_QUERY,
            'variables': {'urlname': settings.MEETUP_GROUP_URLNAME},
        }).encode('utf-8'),
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json',
        },
        method='POST',
    )

    try:
        with urlopen(request, timeout=8) as response:
            result = json.loads(response.read().decode('utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MeetupAPIError('The Meetup API request failed.') from error

    if not isinstance(result, dict):
        raise MeetupAPIError('The Meetup API returned an invalid response.')
    if result.get('errors'):
        raise MeetupAPIError('The Meetup API returned an error.')

    data = result.get('data')
    if not isinstance(data, dict):
        raise MeetupAPIError('The Meetup API response did not include group data.')
    group = data.get('groupByUrlname')
    if not isinstance(group, dict):
        raise MeetupAPIError('The configured Meetup group was not found.')

    connection = group.get('events')
    if not isinstance(connection, dict):
        raise MeetupAPIError('The Meetup API response did not include event data.')
    events = connection.get('edges')
    if not isinstance(events, list):
        raise MeetupAPIError('The Meetup API returned an invalid event list.')
    normalized_events = []
    for edge in events:
        if not isinstance(edge, dict):
            raise MeetupAPIError('The Meetup API returned an invalid event.')
        event = edge.get('node')
        if not isinstance(event, dict):
            raise MeetupAPIError('The Meetup API returned an invalid event.')

        try:
            date_time = datetime.fromisoformat(event['dateTime'].replace('Z', '+00:00'))
            if timezone.is_naive(date_time):
                date_time = timezone.make_aware(date_time)
            normalized_events.append({
                'title': event['title'],
                'url': event['eventUrl'],
                'date_time': date_time,
                'description': event.get('description') or '',
            })
        except (KeyError, TypeError, ValueError) as error:
            raise MeetupAPIError('The Meetup API returned incomplete event details.') from error

    return normalized_events
